#include "so_ranked_http.h"
#include "so_platform.h"
#include "so_tls.h"
#include "so_util.h"
#include "string.h"

#define HTTP_TIMEOUT_MS 5000
#define MAX_UPLOAD (10u * 1000 * 1000)

/* Read from a bounded buffer supplied by the caller. Keep the HTTP worker's
 * stack use small enough to share the matchmaking worker's stack later. */
typedef struct {
	u8 *data;
	u32 cap, used, deadline;
	volatile int *cancel;
} Reply;

static int more(Reply *r)
{
	s32 left = (s32)(r->deadline - so_time_ms());
	if ((r->cancel && *r->cancel) || left <= 0 || r->used >= r->cap)
		return -1;
	int n = so_tls_read(r->data + r->used, r->cap - r->used, (u32)left);
	if (n <= 0)
		return -1;
	r->used += n;
	return 0;
}

static int eol(Reply *r, u32 start)
{
	for (;;) {
		for (u32 i = start; i + 1 < r->used; i++)
			if (r->data[i] == '\r' && r->data[i + 1] == '\n')
				return i;
		if (more(r) < 0)
			return -1;
	}
}

static int ascii_equal(const u8 *p, const char *word, u32 size)
{
	if (strlen(word) != size)
		return 0;
	for (u32 i = 0; i < size; i++) {
		u8 c = p[i];
		if (c >= 'A' && c <= 'Z')
			c += 'a' - 'A';
		if (c != (u8)word[i])
			return 0;
	}
	return 1;
}

static int quantity(const u8 *p, u32 size, unsigned base, u32 limit, u32 *out)
{
	u32 n = 0;
	if (!size)
		return -1;
	for (u32 i = 0; i < size; i++) {
		unsigned digit;
		if (p[i] >= '0' && p[i] <= '9')
			digit = p[i] - '0';
		else if (p[i] >= 'a' && p[i] <= 'f')
			digit = p[i] - 'a' + 10;
		else if (p[i] >= 'A' && p[i] <= 'F')
			digit = p[i] - 'A' + 10;
		else
			return -1;
		if (digit >= base || digit > limit || n > (limit - digit) / base)
			return -1;
		n = n * base + digit;
	}
	*out = n;
	return 0;
}

static int ensure(Reply *r, u32 count)
{
	if (count > r->cap)
		return -1;
	while (r->used < count)
		if (more(r) < 0)
			return -1;
	return 0;
}

static int read_reply(Reply *r, u32 *size)
{
	u32 status, length = 0, pos;
	int line = eol(r, 0), chunked = 0, has_length = 0;
	if (line < 12 || (memcmp(r->data, "HTTP/1.1 ", 9) && memcmp(r->data, "HTTP/1.0 ", 9))
	    || (line > 12 && r->data[12] != ' ')
	    || quantity(r->data + 9, 3, 10, 599, &status) < 0 || status < 200)
		return -1;
	pos = (u32)line + 2;
	for (;;) {
		line = eol(r, pos);
		if (line < 0)
			return -1;
		if ((u32)line == pos)
			break;
		u32 colon = pos, end = line;
		while (colon < end && r->data[colon] != ':')
			colon++;
		if (colon == end || colon == pos || r->data[pos] == ' ' || r->data[pos] == '\t')
			return -1;
		u32 value = colon + 1;
		while (value < end && (r->data[value] == ' ' || r->data[value] == '\t'))
			value++;
		while (end > value && (r->data[end - 1] == ' ' || r->data[end - 1] == '\t'))
			end--;
		if (ascii_equal(r->data + pos, "content-length", colon - pos)) {
			if (has_length || quantity(r->data + value, end - value, 10, r->cap, &length) < 0)
				return -1;
			has_length = 1;
		} else if (ascii_equal(r->data + pos, "transfer-encoding", colon - pos)) {
			if (chunked || !ascii_equal(r->data + value, "chunked", end - value))
				return -1;
			chunked = 1;
		}
		pos = (u32)line + 2;
	}
	pos += 2;
	if (has_length && chunked)
		return -1;
	if (chunked) {
		u32 written = 0;
		for (;;) {
			u32 count;
			line = eol(r, pos);
			if (line < 0 || quantity(r->data + pos, (u32)line - pos, 16, r->cap, &count) < 0)
				return -1;
			pos = (u32)line + 2;
			if (!count) {
				/* Consume trailers, including the final empty line. */
				do {
					line = eol(r, pos);
					if (line < 0)
						return -1;
					if ((u32)line == pos)
						break;
					pos = (u32)line + 2;
				} while (1);
				*size = written;
				return status;
			}
			if (count > r->cap - pos || ensure(r, pos + count + 2) < 0 ||
			    r->data[pos + count] != '\r' || r->data[pos + count + 1] != '\n')
				return -1;
			/* Destination precedes source. memmove is unavailable. */
			for (u32 i = 0; i < count; i++)
				r->data[written + i] = r->data[pos + i];
			written += count;
			pos += count + 2;
		}
	}
	if (!has_length && status != 204 && status != 304)
		return -1;
	if (length > r->cap - pos || ensure(r, pos + length) < 0)
		return -1;
	for (u32 i = 0; i < length; i++)
		r->data[i] = r->data[pos + i];
	*size = length;
	return status;
}

static int valid_target(const char *host, const char *path)
{
	if (!*host || *path != '/')
		return 0;
	for (; *host; host++)
		if (!((*host >= 'a' && *host <= 'z') || (*host >= 'A' && *host <= 'Z')
		    || (*host >= '0' && *host <= '9') || *host == '.' || *host == '-'))
			return 0;
	for (; *path; path++)
		if ((u8)*path <= ' ' || (u8)*path >= 127 || *path == '#')
			return 0;
	return 1;
}

int so_ranked_https(const char *host, u32 addr, u16 port, const u8 *test_root, const char *path,
	const u8 *body, SoRankedHttpRead upload, void *source, u32 size,
	u8 *reply, u32 *reply_size, volatile int *cancel)
{
	int status = -1;
	Reply r = {reply, *reply_size, 0, 0, cancel};
	*reply_size = 0;
	if (!valid_target(host, path) || (test_root && (addr >> 24 != 192 || ((addr >> 16) & 255) != 168)
	    && addr >> 24 != 10 && (addr >> 20) != 0xAC1) || (body && upload) ||
	    ((body || upload) != (size != 0)) ||
	    size > MAX_UPLOAD || r.cap < 64 || (cancel && *cancel))
		return -1;
	const char *content = upload ?
		"application/octet-stream\r\nContent-Encoding: gzip\r\nX-Goog-Content-Length-Range: 0,10000000" :
		"application/json";
	char authority[112];
	int authority_size = port == 443 ? so_snprintf(authority, sizeof(authority), "%s", host) :
		so_snprintf(authority, sizeof(authority), "%s:%u", host, (unsigned)port);
	if (authority_size <= 0 || authority_size >= (int)sizeof(authority))
		return -1;
	int head = so_snprintf((char *)reply, r.cap,
		"%s %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n"
		"Content-Type: %s\r\nContent-Length: %u\r\n\r\n",
		upload ? "PUT" : body ? "POST" : "GET", path, authority, content, (unsigned)size);
	if (head <= 0 || (u32)head >= r.cap)
		return -1;
	so_tls_set_test_root(test_root);
	int opened = so_tls_open(host, addr, port, 1, HTTP_TIMEOUT_MS, cancel);
	so_tls_set_test_root(NULL);
#ifdef SO_WII_ASYNC_CSS
	SoTlsStats timing;
	so_tls_stats(&timing);
	so_log("ranked: HTTPS open %d, TCP %u ms, TLS %u ms, TLS error %d",
		opened, (unsigned)timing.connect_ms, (unsigned)timing.handshake_ms, so_tls_error());
#endif
	if (opened < 0)
		return opened;
	if (so_tls_write(reply, head) != head)
		goto done;
	if (upload) {
		for (u32 offset = 0; offset < size;) {
			u32 count = size - offset < r.cap ? size - offset : r.cap;
			if ((cancel && *cancel) || upload(source, offset, reply, count) != (int)count ||
			    so_tls_write(reply, count) != (int)count)
				goto done;
			offset += count;
		}
	} else if (body && so_tls_write(body, size) != (int)size) {
		goto done;
	}
	r.deadline = so_time_ms() + HTTP_TIMEOUT_MS;
	status = read_reply(&r, reply_size);
done:
	so_tls_close();
	return status;
}
