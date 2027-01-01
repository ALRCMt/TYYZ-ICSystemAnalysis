import SwiftUI

@main
struct LemontApp: App {
    @StateObject private var ble = BleManager()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(ble)
                .preferredColorScheme(.dark)
        }
    }
}
