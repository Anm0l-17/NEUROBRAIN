// Window-only capture. --read emits OCR text over stdout for local policy checks.
import AppKit
import ScreenCaptureKit
import Vision

enum ProbeError: Error { case denied, wrongApp, wrongWindow, focusChanged, invalidInput, markerMissing }

func recognize(_ image: CGImage) throws -> String {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    try VNImageRequestHandler(cgImage: image).perform([request])
    return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}

func containsMarker(_ image: CGImage, _ marker: String) throws -> Bool {
    return try recognize(image).contains(marker)
}

// Each recognized line with its box (0-1, y from the top) so the caller can keep the editor only.
// A whole large window makes the recognizer skip text, so it reads overlapping horizontal strips;
// a line belongs to the one strip whose own part holds its middle, so none is reported twice.
func recognizeLines(_ image: CGImage, strips: Int = 4) throws -> [[String: Any]] {
    let step = image.height / strips
    let margin = max(60, image.height / 25)
    var lines: [[String: Any]] = []
    for strip in 0..<strips {
        let own = Double(strip * step)..<Double(strip == strips - 1 ? image.height : (strip + 1) * step)
        let top = max(0, strip * step - margin)
        let bottom = min(image.height, Int(own.upperBound) + margin)
        guard let part = image.cropping(to: CGRect(x: 0, y: top, width: image.width, height: bottom - top)) else { continue }
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        try VNImageRequestHandler(cgImage: part).perform([request])
        for result in request.results ?? [] {
            guard let best = result.topCandidates(1).first else { continue }
            let box = result.boundingBox
            let y = Double(top) + (1 - Double(box.maxY)) * Double(part.height)
            let height = Double(box.height) * Double(part.height)
            guard own.contains(y + height / 2) else { continue }
            lines.append(["text": best.string, "x": Double(box.minX), "y": y / Double(image.height),
                          "w": Double(box.width), "h": height / Double(image.height), "c": Double(best.confidence)])
        }
    }
    return lines
}

@main struct WindowProbe {
    // The front window, only when it belongs to VS Code.
    @MainActor static func editor() throws -> (id: CGWindowID, title: String) {
        guard CGPreflightScreenCaptureAccess() else { throw ProbeError.denied }
        guard let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]]
        else { throw ProbeError.wrongWindow }
        // The front document window: ordinary layer and big enough not to be a hover, tooltip or overlay.
        // The window list is live; NSWorkspace can stay stale in a command-line program.
        guard let front = windows.first(where: { window in
            guard (window[kCGWindowLayer as String] as? Int) == 0,
                  let bounds = window[kCGWindowBounds as String] as? [String: Any],
                  let width = bounds["Width"] as? Double, let height = bounds["Height"] as? Double else { return false }
            return width >= 400 && height >= 300
        }), let owner = front[kCGWindowOwnerPID as String] as? pid_t,
              NSRunningApplication(processIdentifier: owner)?.bundleIdentifier == "com.microsoft.VSCode"
        else { throw ProbeError.wrongApp }
        guard let id = front[kCGWindowNumber as String] as? CGWindowID else { throw ProbeError.wrongWindow }
        return (id, front[kCGWindowName as String] as? String ?? "")
    }

    @MainActor static func foreground(_ title: String) throws -> CGWindowID {
        let front = try editor()
        guard front.title == title else { throw ProbeError.wrongWindow }
        return front.id
    }

    @MainActor static func capture(_ id: CGWindowID) async throws -> CGImage {
        let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
        guard let window = content.windows.first(where: { $0.windowID == id && $0.owningApplication?.bundleIdentifier == "com.microsoft.VSCode" }),
              try editor().id == id else { throw ProbeError.focusChanged }
        let filter = SCContentFilter(desktopIndependentWindow: window)
        let config = SCStreamConfiguration()
        config.showsCursor = false
        config.width = min(3840, Int(window.frame.width * 2))
        config.height = min(2160, Int(window.frame.height * 2))
        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        guard try editor().id == id else { throw ProbeError.focusChanged }
        return image
    }

    @MainActor static func main() async {
        do {
            let args = CommandLine.arguments
            if args.count == 2 && args[1] == "--permission-status" {
                print(CGPreflightScreenCaptureAccess() ? "authorized" : "permission-required")
                return
            }
            if args.count == 4 && args[1] == "--check" {
                guard let expected = CGWindowID(args[3]), try foreground(args[2]) == expected else {
                    throw ProbeError.focusChanged
                }
                print("{}")
                return
            }
            if args.count == 2 && args[1] == "--self-test" {
                let sample = NSImage(size: NSSize(width: 640, height: 90))
                sample.lockFocus()
                NSColor.white.setFill()
                NSBezierPath(rect: NSRect(origin: .zero, size: sample.size)).fill()
                ("violet dispatch" as NSString).draw(at: NSPoint(x: 24, y: 24),
                    withAttributes: [.font: NSFont.systemFont(ofSize: 34), .foregroundColor: NSColor.black])
                sample.unlockFocus()
                guard let image = sample.cgImage(forProposedRect: nil, context: nil, hints: nil),
                      try containsMarker(image, "violet dispatch"),
                      try !containsMarker(image, "absent marker") else { throw ProbeError.markerMissing }
                print("Synthetic OCR passed")
                return
            }
            // One read of the VS Code window in front: wait up to 20 seconds for the user to switch to it.
            if args.count == 2 && args[1] == "--read-front" {
                guard CGPreflightScreenCaptureAccess() else { throw ProbeError.denied }
                for _ in 0..<40 where (try? editor()) == nil {
                    try await Task.sleep(nanoseconds: 500_000_000)
                }
                try await Task.sleep(nanoseconds: 2_000_000_000)  // let the switch animation finish
                let front = try editor()
                let image = try await capture(front.id)
                let payload: [String: Any] = ["window_id": front.id, "title": front.title, "lines": try recognizeLines(image, strips: 3) + recognizeLines(image, strips: 4)]
                let data = try JSONSerialization.data(withJSONObject: payload)
                print(String(decoding: data, as: UTF8.self))
                return
            }
            guard args.count == 3, !args[1].isEmpty, !args[2].isEmpty else { throw ProbeError.invalidInput }
            let readText = args[1] == "--read"
            let (title, marker) = (readText ? args[2] : args[1], args[2])
            FileHandle.standardError.write(Data("Switch to the approved fictional VS Code window within five seconds.\n".utf8))
            try await Task.sleep(nanoseconds: 5_000_000_000)
            let id = try foreground(title)
            let image = try await capture(id)
            guard try foreground(title) == id else { throw ProbeError.focusChanged }
            let text = try recognize(image)
            guard try foreground(title) == id else { throw ProbeError.focusChanged }
            if readText {
                guard text.utf8.count <= 24000 else { throw ProbeError.invalidInput }
                let data = try JSONSerialization.data(withJSONObject: ["text": text, "window_id": id])
                print(String(decoding: data, as: UTF8.self))
            } else {
                guard text.contains(marker) else { throw ProbeError.markerMissing }
                print("Approved window: expected marker detected")
            }
        } catch {
            if let reason = error as? ProbeError {
                FileHandle.standardError.write(Data("Capture check failed: \(reason)\n".utf8))
            } else {
                FileHandle.standardError.write(Data("Capture error: \(error.localizedDescription)\n".utf8))
            }
            FileHandle.standardError.write(Data("Probe stopped. Check permission, exact foreground title and fictional marker.\n".utf8))
            exit(1)
        }
    }
}
