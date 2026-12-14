import XCTest
@testable import Monitor

final class InputTests: XCTestCase {
    func testPointIsAFractionOfThePictureNotOfTheView() {
        // A 2:1 picture in a square view has bars above and below.
        let view = CGRect(x: 0, y: 0, width: 100, height: 100)
        let video = CGSize(width: 200, height: 100)
        XCTAssertEqual(InputMessage.normalize(CGPoint(x: 50, y: 25), video: video, in: view), CGPoint(x: 0.5, y: 0))
        XCTAssertEqual(InputMessage.normalize(CGPoint(x: 100, y: 100), video: video, in: view), CGPoint(x: 1, y: 1))
        XCTAssertNil(InputMessage.normalize(.zero, video: .zero, in: view))
    }

    func testMessagesAreBigEndian() {
        XCTAssertEqual(InputMessage.squeeze(true), Data([18, 0, 0, 0, 1, 1]))
        XCTAssertEqual(InputMessage.touch(0, finger: 2, at: CGPoint(x: 1, y: 0.5)),
                       Data([17, 0, 0, 0, 10, 0, 2, 0x3F, 0x80, 0, 0, 0x3F, 0, 0, 0]))
        let pen = InputMessage.pen(1, at: .zero, pressure: 1, altitude: 0, azimuth: 0)
        XCTAssertEqual(pen.prefix(6), Data([16, 0, 0, 0, 21, 1]))
        XCTAssertEqual(pen.count, 26)
    }
}
