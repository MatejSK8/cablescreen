import XCTest
@testable import Monitor

final class MessageParserTests: XCTestCase {
    private let first = Data([1, 0, 0, 0, 2, 0x61, 0x62])
    private let second = Data([1, 0, 0, 0, 1, 0x63])

    func testMessageSplitIntoSingleBytes() throws {
        var parser = MessageParser()
        var out: [Data] = []
        for byte in first {
            out += try parser.feed(Data([byte])).map(\.payload)
        }
        XCTAssertEqual(out, [Data("ab".utf8)])
    }

    func testTwoMessagesInOneBlock() throws {
        var parser = MessageParser()
        let out = try parser.feed(first + second)
        XCTAssertEqual(out.map(\.type), [1, 1])
        XCTAssertEqual(out.map(\.payload), [Data("ab".utf8), Data("c".utf8)])
    }

    func testOversizedLengthThrows() {
        var parser = MessageParser()
        // 8 MiB + 1
        XCTAssertThrowsError(try parser.feed(Data([1, 0x00, 0x80, 0x00, 0x01])))
    }
}
