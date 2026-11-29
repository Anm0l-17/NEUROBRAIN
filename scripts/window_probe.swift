// Window-only capture. --read emits OCR text over stdout for local policy checks.
// --frontmost names the front window without capturing it, so that consent can be
// checked first; --capture then reads exactly that window.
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

struct FrontWindow: Equatable {
    let id: CGWindowID
    let bundle: String
    let title: String
}

func emit(_ object: [String: Any]) throws {
    print(String(decoding: try JSONSerialization.data(withJSONObject: object), as: UTF8.self))
}

func containsMarker(_ image: CGImage, _ marker: String) throws -> Bool {
    return try recognize(image).contains(marker)
}

@main struct WindowProbe {
    @MainActor static func foreground(_ title: String) throws -> CGWindowID {
        guard CGPreflightScreenCaptureAccess() else { throw ProbeError.denied }
        guard let app = NSWorkspace.shared.frontmostApplication,
              app.bundleIdentifier == "com.microsoft.VSCode" else { throw ProbeError.wrongApp }
        guard let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]],
              let front = windows.first(where: { ($0[kCGWindowLayer as String] as? Int) == 0 }),
              front[kCGWindowOwnerPID as String] as? pid_t == app.processIdentifier,
              front[kCGWindowName as String] as? String == title,
              let id = front[kCGWindowNumber as String] as? CGWindowID else { throw ProbeError.wrongWindow }
        return id
    }

    // The front window of the frontmost app, whichever app it is.
    @MainActor static func front() throws -> FrontWindow {
        guard CGPreflightScreenCaptureAccess() else { throw ProbeError.denied }
        guard let app = NSWorkspace.shared.frontmostApplication,
              let bundle = app.bundleIdentifier else { throw ProbeError.wrongApp }
        guard let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]],
              let top = windows.first(where: { ($0[kCGWindowLayer as String] as? Int) == 0 }),
              top[kCGWindowOwnerPID as String] as? pid_t == app.processIdentifier,
              let id = top[kCGWindowNumber as String] as? CGWindowID else { throw ProbeError.wrongWindow }
        return FrontWindow(id: id, bundle: bundle, title: top[kCGWindowName as String] as? String ?? "")
    }

    // Captures only `expected`, and gives up if the front window stops matching it.
    @MainActor static func read(_ expected: FrontWindow) async throws -> String {
        guard try front() == expected else { throw ProbeError.focusChanged }
        let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
        guard let window = content.windows.first(where: { $0.windowID == expected.id && $0.title == expected.title && $0.owningApplication?.bundleIdentifier == expected.bundle }),
              try front() == expected else { throw ProbeError.focusChanged }
        let config = SCStreamConfiguration()
        config.showsCursor = false
        config.width = min(3840, Int(window.frame.width * 2))
        config.height = min(2160, Int(window.frame.height * 2))
        let image = try await SCScreenshotManager.captureImage(
            contentFilter: SCContentFilter(desktopIndependentWindow: window), configuration: config)
        guard try front() == expected else { throw ProbeError.focusChanged }
        let text = try recognize(image)
        guard try front() == expected else { throw ProbeError.focusChanged }
        return text
    }

    @MainActor static func main() async {
        do {
            let args = CommandLine.arguments
            if args.count == 2 && args[1] == "--permission-status" {
                print(CGPreflightScreenCaptureAccess() ? "authorized" : "permission-required")
                return
            }
            if args.count == 2 && args[1] == "--frontmost" {
                let window = try front()
                try emit(["window_id": window.id, "bundle_id": window.bundle, "title": window.title])
                return
            }
            if args.count == 5 && args[1] == "--capture" {
                guard let id = CGWindowID(args[2]) else { throw ProbeError.invalidInput }
                let window = FrontWindow(id: id, bundle: args[3], title: args[4])
                let text = try await read(window)
                guard text.utf8.count <= 24000 else { throw ProbeError.invalidInput }
                try emit(["text": text, "window_id": id, "bundle_id": window.bundle, "title": window.title])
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
            guard args.count == 3, !args[1].isEmpty, !args[2].isEmpty else { throw ProbeError.invalidInput }
            let readText = args[1] == "--read"
            let (title, marker) = (readText ? args[2] : args[1], args[2])
            FileHandle.standardError.write(Data("Switch to the approved fictional VS Code window within five seconds.\n".utf8))
            try await Task.sleep(nanoseconds: 5_000_000_000)
            let id = try foreground(title)
            let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
            guard let window = content.windows.first(where: { $0.windowID == id && $0.title == title && $0.owningApplication?.bundleIdentifier == "com.microsoft.VSCode" }),
                  try foreground(title) == id else { throw ProbeError.focusChanged }
            let filter = SCContentFilter(desktopIndependentWindow: window)
            let config = SCStreamConfiguration()
            config.showsCursor = false
            config.width = min(3840, Int(window.frame.width * 2))
            config.height = min(2160, Int(window.frame.height * 2))
            let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
            guard try foreground(title) == id else { throw ProbeError.focusChanged }
            let text = try recognize(image)
            guard try foreground(title) == id else { throw ProbeError.focusChanged }
            if readText {
                guard text.utf8.count <= 24000 else { throw ProbeError.invalidInput }
                let bundle = window.owningApplication?.bundleIdentifier ?? ""
                let data = try JSONSerialization.data(withJSONObject: ["text": text, "window_id": id, "title": title, "bundle_id": bundle])
                print(String(decoding: data, as: UTF8.self))
            } else {
                guard text.contains(marker) else { throw ProbeError.markerMissing }
                print("Approved window: expected marker detected")
            }
        } catch {
            if let reason = error as? ProbeError {
                FileHandle.standardError.write(Data("Capture check failed: \(reason)\n".utf8))
            }
            FileHandle.standardError.write(Data("Probe stopped. Check permission, exact foreground title and fictional marker.\n".utf8))
            // 2: no permission. 3: not this window, not now. 1: anything else.
            switch error as? ProbeError {
            case .denied: exit(2)
            case .wrongApp, .wrongWindow, .focusChanged: exit(3)
            default: exit(1)
            }
        }
    }
}
