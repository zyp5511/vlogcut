import Foundation
import ImageIO
import UniformTypeIdentifiers
import Vision

// Run with: swift review_faces.swift OUTPUT_DIR IMAGE [IMAGE ...]
// All pixel coordinates in index.json use the upright image's top-left origin.
struct Face: Encodable {
    let file: String
    let boundingBox: [Int]
}

struct SuggestedFraming: Encodable {
    let x: Double
    let y: Double
}

struct Review: Encodable {
    let source: String
    var width: Int?
    var height: Int?
    var faces: [Face] = []
    var suggestedFraming: SuggestedFraming?
    var error: String?
}

enum ReviewError: LocalizedError {
    case unreadable, encoding, crop
    var errorDescription: String? {
        switch self {
        case .unreadable: return "Could not read the image."
        case .encoding: return "Could not encode the JPEG."
        case .crop: return "Could not crop the face region."
        }
    }
}

func uprightImage(_ url: URL) throws -> CGImage {
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let props = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
          let width = props[kCGImagePropertyPixelWidth] as? Int,
          let height = props[kCGImagePropertyPixelHeight] as? Int else {
        throw ReviewError.unreadable
    }
    let options: [CFString: Any] = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: max(width, height)
    ]
    guard let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary)
    else { throw ReviewError.unreadable }
    return image
}

func writeJPEG(_ image: CGImage, to url: URL) throws {
    let buffer = NSMutableData()
    guard let destination = CGImageDestinationCreateWithData(
        buffer, UTType.jpeg.identifier as CFString, 1, nil
    ) else { throw ReviewError.encoding }
    CGImageDestinationAddImage(destination, image, [
        kCGImageDestinationLossyCompressionQuality: 0.95
    ] as CFDictionary)
    guard CGImageDestinationFinalize(destination) else { throw ReviewError.encoding }
    try (buffer as Data).write(to: url, options: .atomic)
}

func review(_ source: URL, number: Int, output: URL) -> Review {
    var entry = Review(source: source.path)
    do {
        let image = try uprightImage(source)
        entry.width = image.width
        entry.height = image.height
        let request = VNDetectFaceRectanglesRequest()
        try VNImageRequestHandler(cgImage: image).perform([request])
        let boxes = (request.results ?? []).map(\.boundingBox).sorted { $0.midX < $1.midX }
        let bounds = CGRect(x: 0, y: 0, width: image.width, height: image.height)
        var unionRect = CGRect.null
        for (index, box) in boxes.enumerated() {
            let rect = CGRect(x: box.minX * bounds.width, y: (1 - box.maxY) * bounds.height,
                              width: box.width * bounds.width, height: box.height * bounds.height)
                .integral.intersection(bounds)
            unionRect = unionRect.union(rect)
            let padded = rect.insetBy(dx: -rect.width * 0.25, dy: -rect.height * 0.25)
                .integral.intersection(bounds)
            guard let crop = image.cropping(to: padded) else { throw ReviewError.crop }
            let name = String(format: "%04d-face-%02d.jpg", number, index + 1)
            try writeJPEG(crop, to: output.appendingPathComponent(name))
            entry.faces.append(Face(file: name, boundingBox: [
                Int(rect.minX), Int(rect.minY), Int(rect.width), Int(rect.height)
            ]))
        }
        if !unionRect.isNull, bounds.width > 0, bounds.height > 0 {
            let fx = min(max(unionRect.midX / bounds.width, 0.0), 1.0)
            // Bias slightly above face center so cropped frames preserve natural headroom.
            let fy = min(max((unionRect.minY + unionRect.height * 0.35) / bounds.height, 0.0), 1.0)
            entry.suggestedFraming = SuggestedFraming(
                x: (fx * 1000).rounded() / 1000,
                y: (fy * 1000).rounded() / 1000
            )
        }
    } catch {
        entry.error = error.localizedDescription
    }
    return entry
}

let args = Array(CommandLine.arguments.dropFirst())
guard args.count >= 2 else {
    FileHandle.standardError.write(Data("Usage: swift review_faces.swift OUTPUT_DIR IMAGE [IMAGE ...]\n".utf8))
    exit(2)
}
let output = URL(fileURLWithPath: args[0], isDirectory: true).standardizedFileURL
try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
let entries = args.dropFirst().enumerated().map { index, path in
    autoreleasepool {
        review(URL(fileURLWithPath: path).standardizedFileURL, number: index + 1, output: output)
    }
}
let encoder = JSONEncoder()
encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
let indexURL = output.appendingPathComponent("index.json")
try encoder.encode(entries).write(to: indexURL, options: .atomic)
print(indexURL.path)
if entries.contains(where: { $0.error != nil }) { exit(1) }
