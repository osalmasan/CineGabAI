import Foundation
import Vision

// Keep model output in memory. Return distances, never the feature prints.
var prints = [VNFeaturePrintObservation]()
for file in CommandLine.arguments.dropFirst() {
    try autoreleasepool {
        let request = VNGenerateImageFeaturePrintRequest()
        request.imageCropAndScaleOption = .scaleFit
        try VNImageRequestHandler(url: URL(fileURLWithPath: file), options: [:]).perform([request])
        guard let observation = request.results?.first as? VNFeaturePrintObservation else {
            throw NSError(domain: "VisualContext", code: 1)
        }
        prints.append(observation)
    }
}
var matrix = Array(repeating: Array(repeating: Float(0), count: prints.count), count: prints.count)
for i in prints.indices {
    for j in 0..<i {
        var distance: Float = 0
        try prints[i].computeDistance(&distance, to: prints[j])
        matrix[i][j] = distance
        matrix[j][i] = distance
    }
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: matrix))
