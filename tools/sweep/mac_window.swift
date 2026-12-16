// Print only the game window belonging to the lab's first Dolphin.
import CoreGraphics
let pid = Int(CommandLine.arguments[1])!
for w in CGWindowListCopyWindowInfo([.optionOnScreenOnly,.excludeDesktopElements], kCGNullWindowID) as! [[String:Any]] {
    if w["kCGWindowOwnerPID"] as? Int == pid, w["kCGWindowLayer"] as? Int == 0,
       let bounds = w["kCGWindowBounds"] as? [String:Any],
       (bounds["Width"] as? Double ?? 0) >= 200 {
        print(w["kCGWindowNumber"]!)
        break
    }
}
