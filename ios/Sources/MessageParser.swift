import Foundation

/// Messages on the wire: u8 type, u32 big-endian length, payload.
struct MessageParser {
    static let video: UInt8 = 1
    static let maxLength = 8 * 1024 * 1024

    struct TooLong: Error {}

    private var buffer = Data()

    mutating func feed(_ data: Data) throws -> [(type: UInt8, payload: Data)] {
        buffer.append(data)
        var messages: [(type: UInt8, payload: Data)] = []
        var offset = buffer.startIndex
        while buffer.endIndex - offset >= 5 {
            let length = buffer[(offset + 1)..<(offset + 5)].reduce(0) { $0 << 8 | Int($1) }
            if length > Self.maxLength { throw TooLong() }
            if buffer.endIndex - offset - 5 < length { break }
            let start = offset + 5
            messages.append((buffer[offset], Data(buffer[start..<(start + length)])))
            offset = start + length
        }
        buffer = Data(buffer[offset...])
        return messages
    }
}
