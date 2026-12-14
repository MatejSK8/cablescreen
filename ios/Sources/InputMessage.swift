import AVFoundation

/// What goes back to the computer: u8 type, u32 length, payload. Coordinates are fractions of the picture.
enum InputMessage {
    static func normalize(_ point: CGPoint, video: CGSize, in bounds: CGRect) -> CGPoint? {
        guard video.width > 0, video.height > 0 else { return nil }
        let picture = AVMakeRect(aspectRatio: video, insideRect: bounds)
        guard picture.width > 0, picture.height > 0 else { return nil }
        return CGPoint(x: min(max((point.x - picture.minX) / picture.width, 0), 1),
                       y: min(max((point.y - picture.minY) / picture.height, 0), 1))
    }

    static func pen(_ phase: UInt8, at point: CGPoint, pressure: CGFloat, altitude: CGFloat, azimuth: CGFloat) -> Data {
        var payload = Data([phase])
        for value in [point.x, point.y, pressure, altitude, azimuth] { append(value, to: &payload) }
        return frame(16, payload)
    }

    static func touch(_ phase: UInt8, finger: UInt8, at point: CGPoint) -> Data {
        var payload = Data([phase, finger])
        append(point.x, to: &payload)
        append(point.y, to: &payload)
        return frame(17, payload)
    }

    static func squeeze(_ pressed: Bool) -> Data {
        frame(18, Data([pressed ? 1 : 0]))
    }

    private static func append(_ value: CGFloat, to data: inout Data) {
        var bits = Float(value).bitPattern.bigEndian
        withUnsafeBytes(of: &bits) { data.append(contentsOf: $0) }
    }

    private static func frame(_ type: UInt8, _ payload: Data) -> Data {
        var length = UInt32(payload.count).bigEndian
        var message = Data([type])
        withUnsafeBytes(of: &length) { message.append(contentsOf: $0) }
        return message + payload
    }
}
