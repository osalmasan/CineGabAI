import Foundation
import Vision

// Return only normalized rectangles, with the origin at the top left.
var frames = [[[Double]]]()
for path in CommandLine.arguments.dropFirst() {
    let request = VNDetectFaceRectanglesRequest()
    try VNImageRequestHandler(url: URL(fileURLWithPath:path),options:[:]).perform([request])
    frames.append((request.results ?? []).map {
        let b = $0.boundingBox
        return [Double(b.minX), Double(1-b.maxY), Double(b.maxX), Double(1-b.minY)]
    })
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:frames))
