import CoreMedia
import Foundation

enum H264 {
    /// Cuts an Annex B frame at its 3 or 4 byte start codes.
    static func nalUnits(_ frame: Data) -> [Data] {
        let bytes = [UInt8](frame)
        var units: [Data] = []
        var start: Int?
        var i = 0
        while i + 2 < bytes.count {
            if bytes[i] == 0, bytes[i + 1] == 0, bytes[i + 2] == 1 {
                if let start {
                    let end = bytes[i - 1] == 0 ? i - 1 : i
                    if end > start { units.append(Data(bytes[start..<end])) }
                }
                i += 3
                start = i
            } else {
                i += 1
            }
        }
        if let start, start < bytes.count { units.append(Data(bytes[start...])) }
        return units
    }
}

/// Turns frames into sample buffers; the display layer does the hardware decoding.
final class H264Decoder {
    private var format: CMVideoFormatDescription?
    private var sps = Data()
    private var pps = Data()

    func sampleBuffer(from frame: Data) -> CMSampleBuffer? {
        var picture = Data()
        for unit in H264.nalUnits(frame) {
            switch unit[unit.startIndex] & 0x1F {
            case 7: if unit != sps { sps = unit; format = nil }
            case 8: if unit != pps { pps = unit; format = nil }
            case 1, 5:
                var length = UInt32(unit.count).bigEndian
                withUnsafeBytes(of: &length) { picture.append(contentsOf: $0) }
                picture.append(unit)
            default: break
            }
        }
        if format == nil { format = makeFormat() }
        guard let format, !picture.isEmpty else { return nil }
        return makeSample(picture, format)
    }

    private func makeFormat() -> CMVideoFormatDescription? {
        guard !sps.isEmpty, !pps.isEmpty else { return nil }
        var result: CMVideoFormatDescription?
        let spsBytes = [UInt8](sps), ppsBytes = [UInt8](pps)
        spsBytes.withUnsafeBufferPointer { s in
            ppsBytes.withUnsafeBufferPointer { p in
                let pointers = [s.baseAddress!, p.baseAddress!]
                let sizes = [s.count, p.count]
                _ = CMVideoFormatDescriptionCreateFromH264ParameterSets(
                    allocator: nil, parameterSetCount: 2, parameterSetPointers: pointers,
                    parameterSetSizes: sizes, nalUnitHeaderLength: 4, formatDescriptionOut: &result)
            }
        }
        return result
    }

    private func makeSample(_ picture: Data, _ format: CMVideoFormatDescription) -> CMSampleBuffer? {
        var block: CMBlockBuffer?
        guard CMBlockBufferCreateWithMemoryBlock(
            allocator: nil, memoryBlock: nil, blockLength: picture.count, blockAllocator: nil,
            customBlockSource: nil, offsetToData: 0, dataLength: picture.count,
            flags: kCMBlockBufferAssureMemoryNowFlag, blockBufferOut: &block) == noErr,
            let block else { return nil }
        let copied = picture.withUnsafeBytes {
            CMBlockBufferReplaceDataBytes(with: $0.baseAddress!, blockBuffer: block,
                                          offsetIntoDestination: 0, dataLength: picture.count)
        }
        var sample: CMSampleBuffer?
        var size = picture.count
        guard copied == noErr, CMSampleBufferCreateReady(
            allocator: nil, dataBuffer: block, formatDescription: format, sampleCount: 1,
            sampleTimingEntryCount: 0, sampleTimingArray: nil, sampleSizeEntryCount: 1,
            sampleSizeArray: &size, sampleBufferOut: &sample) == noErr,
            let sample else { return nil }
        // No timestamps: show every frame as soon as it arrives.
        if let attachments = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: true) {
            let first = unsafeBitCast(CFArrayGetValueAtIndex(attachments, 0), to: CFMutableDictionary.self)
            CFDictionarySetValue(
                first,
                Unmanaged.passUnretained(kCMSampleAttachmentKey_DisplayImmediately).toOpaque(),
                Unmanaged.passUnretained(kCFBooleanTrue).toOpaque())
        }
        return sample
    }
}
