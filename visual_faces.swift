import Foundation
import Vision

// Each observation is local and transient. No identity or images are returned.
var frames = [[String: [[Double]]]]()
for path in CommandLine.arguments.dropFirst() where path != "--bodies" {
    let request = VNDetectFaceRectanglesRequest()
    let handler = VNImageRequestHandler(url: URL(fileURLWithPath:path), options:[:])
    try handler.perform([request])
    let faces = (request.results ?? []).map { face -> [Double] in
        let b = face.boundingBox
        return [Double(b.minX), Double(1-b.maxY), Double(b.maxX), Double(1-b.minY)]
    }
    var sample = ["face": faces]
    if #available(macOS 11.0, *) {
        let hands = VNDetectHumanHandPoseRequest()
        hands.maximumHandCount = 4
        if (try? handler.perform([hands])) != nil {
            sample["hand"] = (hands.results ?? []).compactMap { hand -> [Double]? in
                guard let tip = try? hand.recognizedPoint(.indexTip), tip.confidence >= 0.45 else { return nil }
                let x = Double(tip.location.x), y = 1 - Double(tip.location.y)
                return [x-0.02, y-0.02, x+0.02, y+0.02]
            }
        }
    }
    if #available(macOS 10.15, *), CommandLine.arguments.contains("--bodies") {
        let people = VNDetectHumanRectanglesRequest()
        if #available(macOS 12.0, *) { people.upperBodyOnly = false }
        if (try? handler.perform([people])) != nil {
            sample["body"] = (people.results ?? []).compactMap { person -> [Double]? in
                guard person.confidence >= 0.6 else { return nil }
                let b = person.boundingBox
                return [Double(b.minX), Double(1-b.maxY), Double(b.maxX), Double(1-b.minY)]
            }
        }
    }
    frames.append(sample)
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:frames))
