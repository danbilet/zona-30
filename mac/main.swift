import Cocoa
import CoreBluetooth

// This path never initializes AppKit or CoreBluetooth.
if CommandLine.arguments.contains("--check") {
    var test=Receiver()
    test.receive(-55,at:0)
    guard test.level(0)>0 && test.level(4)==0 else {exit(1)}
    print("PD-30 Receiver 1.3.0 OK")
    exit(0)
}
let app = NSApplication.shared
let amber = NSColor(srgbRed: 0.99, green: 0.69, blue: 0.24, alpha: 1)
let paper = NSColor(srgbRed: 0.93, green: 0.93, blue: 0.84, alpha: 1)
let muted = NSColor(srgbRed: 0.65, green: 0.73, blue: 0.65, alpha: 1)
let dark = NSColor(srgbRed: 0.067, green: 0.089, blue: 0.080, alpha: 1)
let now = { ProcessInfo.processInfo.systemUptime }

final class Panel: NSView {
    var status = "Очікую на запуск"
    var message = "Увімкни приймач або перевір шкалу в деморежимі."
    var level = 0
    var details = ""
    var demo = false
    override func draw(_ dirty: NSRect) {
        func label(_ text:String,_ x:Int,_ y:Int,_ size:CGFloat,_ color:NSColor,_ mono:Bool=true) {
            let font = mono ? NSFont.monospacedSystemFont(ofSize:size,weight:.medium) : NSFont.systemFont(ofSize:size,weight:.bold)
            (text as NSString).draw(at:NSPoint(x:x,y:y),withAttributes:[.font:font,.foregroundColor:color])
        }
        dark.setFill();bounds.fill()
        let tint = demo ? NSColor.systemTeal : amber
        label("ЗОНА–30    /    ПОЛЬОВИЙ ПРИЙМАЧ",32,393,14,tint)
        label(demo ? "ТЕСТ   •   БЕЗ ЕФІРУ" : "КАНАЛ   30 · 26",484,393,13,tint)
        muted.withAlphaComponent(0.35).setFill(); NSRect(x:32,y:375,width:616,height:1).fill()
        label(status,30,302,37,paper,false)
        label(message,32,271,16,muted,false)
        for i in 0..<13 {
            for j in 0..<8 {
                let x = 33+i*48
                let y = 142+j*13
                let c = i < level ? tint : muted.withAlphaComponent(0.15)
                c.setFill()
                NSBezierPath(roundedRect:NSRect(x:x,y:y,width:38,height:9),xRadius:1,yRadius:1).fill()
            }
        }
        label(details,32,107,14,paper)
        label("Більше стовпчиків — тепліше. Менше — холодніше.",32,77,13,muted)
    }
}
final class Control: NSObject, NSApplicationDelegate, CBCentralManagerDelegate {
    var window:NSWindow!
    var central:CBCentralManager?
    var live = false
    let activity = ScanActivity()
    var demoStart = 0.0
    var meter = Receiver()
    var tick:Timer?
    var lastSeen:TimeInterval = -100
    let panel = Panel(frame:NSRect(x:0,y:0,width:680,height:440))
    func applicationDidFinishLaunching(_ note:Notification) {
        let menu = NSMenu()
        let item = NSMenuItem()
        menu.addItem(item)
        let submenu = NSMenu()
        submenu.addItem(withTitle:"Завершити",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        item.submenu = submenu
        app.mainMenu = menu
        window = NSWindow(contentRect:panel.frame, styleMask:[.titled,.closable,.miniaturizable],backing:.buffered,defer:false)
        window.title="ZONA 30   /   Резервний канал"
        window.contentView=panel
        window.appearance=NSAppearance(named:.darkAqua)
        window.center()
        let buttons:[(String,Selector,Int,Int)]=[("Приймати сигнал",#selector(scan),28,182),("Демо шкали",#selector(simulate),220,151),("Стоп",#selector(stop),378,98),("Вийти",#selector(quit),551,102)]
        for (title,action,x,w) in buttons {
            let btn = NSButton(title:title,target:self,action:action)
            btn.bezelStyle = .rounded
            btn.frame=NSRect(x:x,y:19,width:w,height:36)
            panel.addSubview(btn)
        }
        tick=Timer.scheduledTimer(withTimeInterval:0.2,repeats:true){[weak self] _ in self?.refresh()}
        if CommandLine.arguments.contains("--preview") {
            panel.demo=true; demoStart=now()-4.3;refresh()
            let rep=panel.bitmapImageRepForCachingDisplay(in: panel.bounds)!
            panel.cacheDisplay(in:panel.bounds,to:rep)
            try! rep.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:CommandLine.arguments.last!))
            quit();return
        }
        window.makeKeyAndOrderFront(nil);app.activate(ignoringOtherApps:true)
        if CommandLine.arguments.contains("--live"){scan()}
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool {true}
    func applicationWillTerminate(_ note:Notification){stop()}
    @objc func quit(){app.terminate(nil)}
    @objc func scan(){
        stop()
        live=true
        panel.status="Запуск Bluetooth"
        panel.message="Дозволь доступ до Bluetooth, якщо Mac запитає."
        if central==nil {central=CBCentralManager(delegate:self,queue:nil)}
        else {centralManagerDidUpdateState(central!)}
    }
    @objc func stop(){
        activity.setScanning(false)
        if central?.isScanning == true {central?.stopScan()}
        lastSeen=now();meter=Receiver(); live=false; panel.demo=false; panel.level=0
        panel.status="Приймач вимкнено";panel.details=""
        panel.message="Увімкни приймач або перевір шкалу в деморежимі."
        panel.needsDisplay=true
    }
    @objc func simulate(){stop();panel.demo=true;demoStart=now();refresh()}
    func centralManagerDidUpdateState(_ central:CBCentralManager){
        guard live else{return}
        if central.state == .poweredOn {
            activity.setScanning(true)
            central.scanForPeripherals(withServices:nil,options:[CBCentralManagerScanOptionAllowDuplicatesKey:true])
        } else {
            activity.setScanning(false)
            panel.status = central.state == .unauthorized ? "Немає дозволу" : "Bluetooth недоступний"
            panel.message = central.state == .unauthorized ? "Параметри системи → Приватність і безпека → Bluetooth." : "Перевір Bluetooth на Mac або зачекай кілька секунд."
            panel.level=0;panel.details="";panel.needsDisplay=true
        }
    }
    func centralManager(_ central:CBCentralManager,didDiscover peripheral:CBPeripheral,advertisementData:[String:Any],rssi RSSI:NSNumber) {
        guard live else{return}
        lastSeen=now()
        guard let bytes=advertisementData[CBAdvertisementDataManufacturerDataKey] as? Data, Receiver.target(bytes) else{return}
        meter.receive(RSSI.intValue,at:now())
    }
    func refresh(){
        activity.setScanning(live && central?.isScanning == true && central?.state == .poweredOn)
        var t = now()
        if panel.demo {
            t = now()-demoStart
            panel.level = Int(6.99*(1-cos(t*0.68)))
            panel.status="Демонстрація шкали"
            panel.message="Сигнал змодельовано. Для пошуку натисни «Приймати сигнал»."
            panel.details="ДЕМО    /    Bluetooth не використовується"
        } else if live && central?.isScanning == true {
            panel.level=meter.level(t)
            let lvl=panel.level
            panel.status = lvl==0 ? (meter.count>0 ? "Сигнал втрачено" : "Пошук сигналу") : (lvl>=11 ? "Сильний сигнал" : (lvl>=6 ? "Сигнал мітки" : "Сигнал слабкий"))
            if lvl == 0 {
                panel.message = meter.count>0 ? "Повернись туди, де востаннє був сигнал." : "Шукаю мітку 30 · 26."
            } else {
                panel.message = lvl>=11 ? "Оглянь найближчі схованки." : "Рухайся туди, де шкала заповнюється."
            }
            if t-lastSeen>12 {panel.message="Ефір порожній. Натисни «Стоп», потім «Приймати сигнал»."}
            let db = lvl==0 ? "—" : String(Int(meter.value.rounded()))
            panel.details="РІВЕНЬ   \(lvl)/13     RSSI   \(db) dBm     ПАКЕТІВ   \(meter.count)"
        }
        panel.needsDisplay=true
    }
}
let controller=Control()
app.setActivationPolicy(.regular)
app.delegate=controller
app.run()
