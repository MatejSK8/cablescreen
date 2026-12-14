import XCTest
@testable import Monitor

final class H264Tests: XCTestCase {
    func testSplitsBothStartCodeLengths() {
        let frame = Data([0, 0, 0, 1, 0x09, 0xF0, 0, 0, 1, 0x67, 0x53,
                          0, 0, 0, 1, 0x68, 0x50, 0, 0, 1, 0x65, 0x4B])
        let units = H264.nalUnits(frame)
        XCTAssertEqual(units.map { $0.first! & 0x1F }, [9, 7, 8, 5])
        XCTAssertEqual(units[1], Data([0x67, 0x53]))
    }

    func testDeltaBeforeParameterSetsGivesNothing() {
        let decoder = H264Decoder()
        XCTAssertNil(decoder.sampleBuffer(from: Data([0, 0, 1, 0x41, 0x01])))
    }
}
