/* Included only by the host platform adapter. One waiter per wake event. */
#include <pthread.h>
#include <time.h>
#include <unistd.h>
#include <dirent.h>
#include <sys/stat.h>
static pthread_mutex_t mutexes[MAX_OBJECTS];
static int mutex_count, event_count;
static struct {
	pthread_mutex_t lock;
	pthread_cond_t condition;
	int signalled;
} events[MAX_OBJECTS];

static u64 origin;

u64 so_time_us(void)
{
	return clock_gettime_nsec_np(CLOCK_MONOTONIC) / 1000 - origin;
}

void so_sleep_us(u32 us)
{
	struct timespec t = {us / 1000000, (us % 1000000) * 1000};
	nanosleep(&t, NULL);
}

int so_mutex_init(SoMutex *m)
{
	if (mutex_count >= MAX_OBJECTS)
		return -1;
	m->queue = mutex_count++;
	return pthread_mutex_init(&mutexes[m->queue], NULL) ? -1 : 0;
}

void so_mutex_lock(SoMutex *m) { pthread_mutex_lock(&mutexes[m->queue]); }
void so_mutex_unlock(SoMutex *m) { pthread_mutex_unlock(&mutexes[m->queue]); }

int so_event_init(SoEvent *e)
{
	if (event_count >= MAX_OBJECTS)
		return -1;
	int i = e->queue = event_count++;
	return pthread_mutex_init(&events[i].lock, NULL) || pthread_cond_init(&events[i].condition, NULL) ? -1 : 0;
}

void so_event_signal(SoEvent *e)
{
	int i = e->queue;
	pthread_mutex_lock(&events[i].lock);
	events[i].signalled = 1;
	pthread_cond_signal(&events[i].condition);
	pthread_mutex_unlock(&events[i].lock);
}

int so_event_wait(SoEvent *e, u32 timeout_us)
{
	int i = e->queue;
	u64 end = so_time_us() + timeout_us;
	pthread_mutex_lock(&events[i].lock);
	while (!events[i].signalled) {
		if (!timeout_us) {
			pthread_cond_wait(&events[i].condition, &events[i].lock);
			continue;
		}
		u64 now = so_time_us();
		if (now >= end)
			break;
		u64 us = end - now;
		struct timespec t = {us / 1000000, (us % 1000000) * 1000};
		if (pthread_cond_timedwait_relative_np(&events[i].condition, &events[i].lock, &t))
			break;
	}
	int result = events[i].signalled;
	events[i].signalled = 0;
	pthread_mutex_unlock(&events[i].lock);
	return result;
}

typedef struct {
	u32 (*entry)(void *);
	void *arg;
} MacLaunch;

static void *mac_thread(void *ptr)
{
	MacLaunch l = *(MacLaunch *)ptr;
	free(ptr);
	l.entry(l.arg);
	return NULL;
}

s32 so_thread_start(u32 (*entry)(void *), void *arg, void *stack_top, u32 stack_size, u32 priority)
{
	pthread_t thread;
	MacLaunch *l = malloc(sizeof(*l));
	if (!l)
		return -1;
	*l = (MacLaunch){entry, arg};
	if (pthread_create(&thread, NULL, mac_thread, l)) {
		free(l);
		return -1;
	}
	pthread_detach(thread);
	return 1;
}

int so_platform_init(void)
{
	origin = clock_gettime_nsec_np(CLOCK_MONOTONIC) / 1000;
	return 0;
}
