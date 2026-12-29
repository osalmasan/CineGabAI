import AVFoundation
import AppKit

func stop(_ reason: String) -> Never {
    FileHandle.standardError.write(Data((reason + "\n").utf8))
    exit(1)
}
let args = CommandLine.arguments
guard args.count == 4, let count = Int(args[3]), (1...60).contains(count) else {
    stop("sample.swift MOVIE NEW_FOLDER COUNT(1-60)")
}
let source = URL(fileURLWithPath: args[1])
let dest = URL(fileURLWithPath: args[2], isDirectory: true)
let asset = AVURLAsset(url: source)
do {
    let duration = try await asset.load(.duration).seconds
    guard duration.isFinite, duration > 0,
          let track = try await asset.loadTracks(withMediaType: .video).first else {
        stop("No playable video")
    }
    let fps = try await track.load(.nominalFrameRate)
    let audio = try await asset.loadTracks(withMediaType: .audio).count
    try FileManager.default.createDirectory(at: dest, withIntermediateDirectories: false)
    let reader = AVAssetImageGenerator(asset: asset)
    reader.appliesPreferredTrackTransform = true
    reader.maximumSize = CGSize(width: 960, height: 960)
    reader.requestedTimeToleranceBefore = .zero
    reader.requestedTimeToleranceAfter = .zero
    var samples = [[String: Any]]()
    for i in 0..<count {
        let time = CMTime(seconds: duration * (Double(i)+0.5)/Double(count), preferredTimescale: 60000)
        let frame = try await reader.image(at: time)
        let name = String(format: "%03d.jpg", i)
        guard let jpg = NSBitmapImageRep(cgImage: frame.image).representation(using: .jpeg, properties: [.compressionFactor: 0.86]) else {
            stop("JPEG conversion failed")
        }
        try jpg.write(to: dest.appendingPathComponent(name), options: .withoutOverwriting)
        samples.append(["file": name, "seconds": frame.actualTime.seconds])
    }
    let index: [String: Any] = ["source":source.path, "duration":duration, "fps":fps,
                               "audioTracks":audio, "samples":samples]
    try JSONSerialization.data(withJSONObject:index, options:[.prettyPrinted,.sortedKeys])
        .write(to: dest.appendingPathComponent("index.json"), options: .withoutOverwriting)
} catch { stop(error.localizedDescription) }
