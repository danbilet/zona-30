import Foundation

struct Receiver {
    var samples = [Int]()
    var last: TimeInterval = -100
    var count = 0
    var value = -100.0
    static func target(_ data: Data) -> Bool {
        let b = Array(data)
        return b.count >= 25 && b.prefix(4).elementsEqual([76,0,2,21]) &&
               b[20...23].elementsEqual([0,30,0,26])
    }
    mutating func receive(_ rssi: Int, at time: TimeInterval) {
        guard (-126 ... -1).contains(rssi) else {return}
        if time-last >= 4 {samples.removeAll()}
        samples.append(rssi)
        if samples.count>5 {samples.removeFirst()}
        let median = Double(samples.sorted()[samples.count/2])
        let weight = max(0.03,min(0.85,1-exp(-(time-last)/0.55)))
        value = samples.count==1 ? median : (1-weight)*value+weight*median
        count += 1
        last = time
    }
    func level(_ time: TimeInterval) -> Int {
        guard time-last < 4 else {return 0}
        return max(1,min(13,1+Int((value+92)/3.3)))
    }
}

// Keeping the lid open is still necessary. Do not change global sleep settings.
final class ScanActivity {
    private var token: NSObjectProtocol?
    var active: Bool {token != nil}
    func setScanning(_ enabled:Bool) {
        if enabled && token == nil {
            token=ProcessInfo.processInfo.beginActivity(
                options:[.idleSystemSleepDisabled,.idleDisplaySleepDisabled],
                reason:"PD-30 active receiver")
        } else if !enabled, let current=token {
            ProcessInfo.processInfo.endActivity(current)
            token=nil
        }
    }
    deinit {setScanning(false)}
}
