import Foundation
import AVFoundation
import Vision

struct Job: Decodable {
    let path: String
    let images: [String]
    let times: [Double]
}

func describe(_ image: CGImage, _ second: Double) throws -> [String: Any] {
    let labels = VNClassifyImageRequest()
    let faces = VNDetectFaceRectanglesRequest()
    try VNImageRequestHandler(cgImage: image).perform([labels, faces])
    var tags = [String: Double]()
    for item in (labels.results ?? []).prefix(18) where item.confidence >= 0.05 {
        tags[item.identifier] = (Double(item.confidence)*100).rounded()/100
    }
    let boxes = (faces.results ?? []).map { $0.boundingBox }
    var pixels = [UInt8](repeating: 0, count: 72)
    pixels.withUnsafeMutableBytes { raw in
        let ctx = CGContext(data: raw.baseAddress, width: 9, height: 8, bitsPerComponent: 8,
                            bytesPerRow: 9, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0)!
        ctx.interpolationQuality = .high
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: 9, height: 8))
    }
    var hash: UInt64 = 0
    for i in 0..<72 where i%9 != 8 {
        hash = (hash << 1) | (pixels[i] > pixels[i+1] ? 1 : 0)
    }
    return ["time":second, "tags":tags, "faces":boxes.count,
            "close":(boxes.map { $0.height }.max() ?? 0) > 0.28,
            "hash":String(hash,radix:16), "light":Double(pixels.map(Int.init).reduce(0,+))/18360,
            "horizontal":image.width >= image.height]
}

func scan(_ job: Job) throws -> [String: Any] {
    var frames = [[String: Any]]()
    var result = [String: Any]()
    if job.images.isEmpty {
        let asset = AVURLAsset(url: URL(fileURLWithPath: job.path))
        guard let track = asset.tracks(withMediaType:.video).first else { throw CocoaError(.fileReadCorruptFile) }
        let duration = track.timeRange.duration.seconds
        let fps = Double(track.nominalFrameRate)
        guard duration.isFinite && duration > 0 && fps > 0 else { throw CocoaError(.fileReadCorruptFile) }
        result["fps"] = fps
        result["frames"] = Int((duration*fps).rounded())
        let gen = AVAssetImageGenerator(asset: asset)
        gen.appliesPreferredTrackTransform = true
        gen.maximumSize = CGSize(width:480,height:480)
        gen.requestedTimeToleranceAfter = .zero
        gen.requestedTimeToleranceBefore = .zero
        let count = min(12,max(1,Int(ceil(duration/3))))
        for i in 0..<count {
            var actual = CMTime.zero
            let target = CMTime(seconds:duration*(Double(i)+0.5)/Double(count),preferredTimescale:60000)
            let image = try gen.copyCGImage(at:target,actualTime:&actual)
            frames.append(try describe(image,actual.seconds))
        }
    } else {
        for (path,time) in zip(job.images,job.times) {
            guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath:path) as CFURL,nil),
                  let image = CGImageSourceCreateImageAtIndex(src,0,nil) else { throw CocoaError(.fileReadCorruptFile) }
            frames.append(try describe(image,time))
        }
    }
    result["samples"] = frames
    return result
}

while let line = readLine() {
    autoreleasepool {
        do {
            let job = try JSONDecoder().decode(Job.self,from:Data(line.utf8))
            let data = try JSONSerialization.data(withJSONObject:scan(job))
            FileHandle.standardOutput.write(data + Data([10]))
        } catch {
            FileHandle.standardOutput.write(Data("{}\n".utf8))
        }
    }
}
