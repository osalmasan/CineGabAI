// Local raw frame worker. One byte of matte per output pixel.
import Foundation
import Vision
import Metal
import CoreGraphics

func stop(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message+"\n").utf8))
    exit(1)
}
let args = CommandLine.arguments
guard args.count == 4, let w = Int(args[2]), let h = Int(args[3]),
      (64...4096).contains(w), (64...4096).contains(h) else { stop("Invalid frame size") }
let mode = args[1]
let input = FileHandle.standardInput
let output = FileHandle.standardOutput
func read(_ count: Int) -> Data? {
    var bytes = Data()
    while bytes.count < count {
        let part = input.readData(ofLength: count - bytes.count)
        if part.isEmpty {
            if bytes.isEmpty { return nil }
            stop("Truncated frame")
        }
        bytes.append(part)
    }
    return bytes
}

if mode == "people" {
    let request = VNGeneratePersonSegmentationRequest()
    request.qualityLevel = .accurate
    request.outputPixelFormat = kCVPixelFormatType_OneComponent8
    let handler = VNSequenceRequestHandler()
    while let frame = read(w*h*3) {
        try autoreleasepool {
            guard let provider = CGDataProvider(data: frame as CFData),
                  let image = CGImage(width:w,height:h,bitsPerComponent:8,bitsPerPixel:24,
                       bytesPerRow:w*3,space:CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo:CGBitmapInfo(rawValue:0),provider:provider,decode:nil,
                       shouldInterpolate:false,intent:.defaultIntent) else { stop("Bad image") }
            try handler.perform([request],on:image)
            guard let buffer = request.results?.first?.pixelBuffer else { stop("Missing person mask") }
            CVPixelBufferLockBaseAddress(buffer,.readOnly)
            defer { CVPixelBufferUnlockBaseAddress(buffer,.readOnly) }
            let sw = CVPixelBufferGetWidth(buffer), sh = CVPixelBufferGetHeight(buffer)
            let stride = CVPixelBufferGetBytesPerRow(buffer)
            let pixels = CVPixelBufferGetBaseAddress(buffer)!.assumingMemoryBound(to:UInt8.self)
            var result = [UInt8](repeating:0,count:w*h)
            for y in 0..<h {
                for x in 0..<w { result[y*w+x] = pixels[(y*sh/h)*stride+x*sw/w] }
            }
            output.write(Data(result))
        }
    }
} else {
    guard ["tides","ember"].contains(mode), let gpu = MTLCreateSystemDefaultDevice(),
          let queue = gpu.makeCommandQueue(), let buffer = gpu.makeBuffer(length:w*h,options:.storageModeShared)
          else { stop("Metal device or mode unavailable") }
    let source = """
    #include <metal_stdlib>
    using namespace metal;
    kernel void reveal(device uchar *result [[buffer(0)]],constant float2 &control [[buffer(1)]],
                       uint2 pos [[thread_position_in_grid]],uint2 dims [[threads_per_grid]]) {
        float2 uv=(float2(pos)+0.5)/float2(dims);
        float t=control.x;
        float phase=6.2831853*t;
        float v=uv.y+0.055*sin(uv.x*6.0+phase)+0.018*sin(uv.x*19.0-phase);
        float2 q=uv-float2(0.34,0.57);
        float edge=length(q)+0.038*sin(20*q.y+phase)*sin(28*q.x)+0.014*cos(62*q.y+32*q.x);
        float field=control.y>0.5 ? edge : v;
        float mask=smoothstep(field-0.065,field+0.065,1.4*t-0.2);
        result[pos.y*dims.x+pos.x]=uchar(round(mask*255.0));
    }
    """
    let lib = try gpu.makeLibrary(source:source,options:nil)
    let pipeline = try gpu.makeComputePipelineState(function:lib.makeFunction(name:"reveal")!)
    while let tick = read(1) {
        autoreleasepool {
            var control = SIMD2<Float>(Float(tick[0])/255,mode=="ember" ? 1 : 0)
            let command = queue.makeCommandBuffer()!
            let encoder = command.makeComputeCommandEncoder()!
            encoder.setComputePipelineState(pipeline)
            encoder.setBuffer(buffer,offset:0,index:0)
            encoder.setBytes(&control,length:MemoryLayout.size(ofValue:control),index:1)
            encoder.dispatchThreads(MTLSize(width:w,height:h,depth:1),threadsPerThreadgroup:MTLSize(width:16,height:16,depth:1))
            encoder.endEncoding()
            command.commit()
            command.waitUntilCompleted()
            guard command.status == .completed else { stop("Metal compute failed") }
            output.write(Data(bytes:buffer.contents(),count:w*h))
        }
    }
}
