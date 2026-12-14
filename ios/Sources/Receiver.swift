import Foundation
import Network

/// Accepts one connection at a time on loopback, which is where usbmuxd delivers.
final class Receiver {
    var onFrame: (Data) -> Void = { _ in }
    var onConnected: (Bool) -> Void = { _ in }

    private let port: NWEndpoint.Port
    private let queue: DispatchQueue
    private var listener: NWListener?
    private var connection: NWConnection?
    private var parser = MessageParser()
    private var wanted = false
    private let idleLimit: TimeInterval
    private var silence: DispatchWorkItem?

    init(port: UInt16, queue: DispatchQueue = .main, idleLimit: TimeInterval = 3) {
        self.idleLimit = idleLimit
        self.port = NWEndpoint.Port(rawValue: port)!
        self.queue = queue
    }

    func start() {
        wanted = true
        listen()
    }

    func stop() {
        wanted = false
        listener?.cancel()
        listener = nil
        drop()
    }

    /// Already framed input going back to the computer; dropped when nobody is connected.
    func send(_ message: Data) {
        connection?.send(content: message, completion: .idempotent)
    }

    private func listen() {
        let parameters = NWParameters.tcp
        parameters.requiredInterfaceType = .loopback
        parameters.allowLocalEndpointReuse = true
        guard let listener = try? NWListener(using: parameters, on: port) else { return retry() }
        listener.newConnectionHandler = { [weak self] in self?.accept($0) }
        listener.stateUpdateHandler = { [weak self, weak listener] state in
            guard case .failed = state, let self, self.listener === listener else { return }
            listener?.cancel()
            self.retry()
        }
        listener.start(queue: queue)
        self.listener = listener
    }

    private func retry() {
        listener = nil
        queue.asyncAfter(deadline: .now() + 1) { [weak self] in
            guard let self, self.wanted, self.listener == nil else { return }
            self.listen()
        }
    }

    private func accept(_ new: NWConnection) {
        guard connection == nil else { return new.cancel() }
        connection = new
        parser = MessageParser()
        new.stateUpdateHandler = { [weak self, weak new] state in
            guard let self, self.connection === new else { return }
            switch state {
            case .ready: self.onConnected(true)
            case .failed, .cancelled: self.drop()
            default: break
            }
        }
        new.start(queue: queue)
        watchSilence()
        read(new)
    }

    private func read(_ source: NWConnection) {
        source.receive(minimumIncompleteLength: 1, maximumLength: 1 << 20) { [weak self] data, _, isComplete, error in
            guard let self, self.connection === source else { return }
            if let data {
                self.watchSilence()
                do {
                    for message in try self.parser.feed(data) where message.type == MessageParser.video {
                        self.onFrame(message.payload)
                    }
                } catch {
                    return self.drop()
                }
            }
            if isComplete || error != nil { return self.drop() }
            self.read(source)
        }
    }

    /// The computer sends all the time. Silence means a dead link that was never closed,
    /// and keeping it would turn away every new connection.
    private func watchSilence() {
        silence?.cancel()
        let work = DispatchWorkItem { [weak self] in self?.drop() }
        silence = work
        queue.asyncAfter(deadline: .now() + idleLimit, execute: work)
    }

    private func drop() {
        silence?.cancel()
        guard let old = connection else { return }
        connection = nil
        old.cancel()
        onConnected(false)
    }
}
