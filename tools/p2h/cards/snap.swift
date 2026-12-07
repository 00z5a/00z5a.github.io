import Cocoa
import WebKit

// usage: snap <html-file> <out.png> <width> <height> [scale]
let args = CommandLine.arguments
guard args.count >= 5 else { FileHandle.standardError.write("usage\n".data(using: .utf8)!); exit(2) }
let htmlURL = URL(fileURLWithPath: args[1])
let outPath = args[2]
let W = CGFloat(Double(args[3]) ?? 800), H = CGFloat(Double(args[4]) ?? 600)
let scale = CGFloat(Double(args.count > 5 ? args[5] : "1") ?? 1)

final class D: NSObject, WKNavigationDelegate {
    let web: WKWebView
    init(web: WKWebView) { self.web = web }
    func webView(_ w: WKWebView, didFinish navigation: WKNavigation!) {
        // give layout/fonts a moment, then snapshot
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) {
            let cfg = WKSnapshotConfiguration()
            cfg.rect = CGRect(x: 0, y: 0, width: W, height: H)
            cfg.snapshotWidth = NSNumber(value: Double(W * scale))
            w.takeSnapshot(with: cfg) { img, err in
                guard let img = img, let tiff = img.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
                      let png = rep.representation(using: .png, properties: [:]) else {
                    FileHandle.standardError.write("snapshot failed: \(String(describing: err))\n".data(using: .utf8)!); exit(1)
                }
                try? png.write(to: URL(fileURLWithPath: outPath))
                print("ok \(outPath) \(rep.pixelsWide)x\(rep.pixelsHigh)")
                exit(0)
            }
        }
    }
    func webView(_ w: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { FileHandle.standardError.write("fail \(error)\n".data(using: .utf8)!); exit(1) }
    func webView(_ w: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { FileHandle.standardError.write("failp \(error)\n".data(using: .utf8)!); exit(1) }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let web = WKWebView(frame: NSRect(x: 0, y: 0, width: W, height: H))
let win = NSWindow(contentRect: NSRect(x: -3000, y: -3000, width: W, height: H), styleMask: [.borderless], backing: .buffered, defer: false)
win.contentView = web
win.orderBack(nil)
let d = D(web: web)
web.navigationDelegate = d
web.loadFileURL(htmlURL, allowingReadAccessTo: URL(fileURLWithPath: "/"))
DispatchQueue.main.asyncAfter(deadline: .now() + 40) { FileHandle.standardError.write("timeout\n".data(using: .utf8)!); exit(3) }
app.run()
