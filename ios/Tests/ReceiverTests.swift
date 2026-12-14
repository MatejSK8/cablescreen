import Network
import XCTest
@testable import Monitor

final class ReceiverTests: XCTestCase {
    // A port per test: the previous listener may not have let go of its port yet.
    private static var nextPort: UInt16 = 47399
    private var port: UInt16 = 0
    private var receiver: Receiver!
    private var frames: [Data] = []
    private var frameArrived: XCTestExpectation?

    override func setUp() {
        super.setUp()
        frames = []
        Self.nextPort += 1
        port = Self.nextPort
        receiver = Receiver(port: port, idleLimit: 1)
        receiver.onFrame = { [unowned self] frame in
            frames.append(frame)
            frameArrived?.fulfill()
        }
        receiver.start()
    }

    override func tearDown() {
        receiver.stop()
        super.tearDown()
    }

    private func connect() -> NWConnection {
        let ready = expectation(description: "connected")
        let connection = NWConnection(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: port)!, using: .tcp)
        connection.stateUpdateHandler = { [weak connection] state in
            switch state {
            case .ready: ready.fulfill()
            // The listener may not be listening yet; try again instead of waiting for a network change.
            case .waiting: DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { connection?.restart() }
            default: break
            }
        }
        connection.start(queue: .main)
        wait(for: [ready], timeout: 5)
        return connection
    }

    private func expectClosed(_ connection: NWConnection) {
        let closed = expectation(description: "closed")
        connection.receive(minimumIncompleteLength: 1, maximumLength: 1) { _, _, isComplete, error in
            if isComplete || error != nil { closed.fulfill() }
        }
        wait(for: [closed], timeout: 5)
    }

    private func deliver(_ text: String, over connection: NWConnection) {
        frameArrived = expectation(description: text)
        let payload = Data(text.utf8)
        connection.send(content: Data([1, 0, 0, 0, UInt8(payload.count)]) + payload,
                        completion: .idempotent)
        wait(for: [frameArrived!], timeout: 5)
        frameArrived = nil
        XCTAssertEqual(frames.last, payload)
    }

    func testDeliversFrameAndRefusesSecondConnection() {
        let first = connect()
        deliver("one", over: first)
        expectClosed(connect())
        deliver("two", over: first)
        first.cancel()
    }

    func testInputGoesBackOverTheSameConnection() {
        let computer = connect()
        deliver("frame", over: computer)
        let arrived = expectation(description: "input")
        computer.receive(minimumIncompleteLength: 6, maximumLength: 64) { data, _, _, _ in
            XCTAssertEqual(data, InputMessage.squeeze(true))
            arrived.fulfill()
        }
        receiver.send(InputMessage.squeeze(true))
        wait(for: [arrived], timeout: 5)
        computer.cancel()
    }

    func testSilentConnectionIsDroppedAndNextOneWorks() {
        let dead = connect()
        expectClosed(dead)
        let good = connect()
        deliver("back", over: good)
        good.cancel()
    }

    func testNonsenseLengthClosesAndNextConnectionWorks() {
        let bad = connect()
        bad.send(content: Data([1, 0xFF, 0xFF, 0xFF, 0xFF]), completion: .idempotent)
        expectClosed(bad)
        let good = connect()
        deliver("again", over: good)
        good.cancel()
    }
}
