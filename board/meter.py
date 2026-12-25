"""Radio protocol and smoothing, shared by offline tests and the board."""
from statistics import median_high
from collections import deque
from math import exp


def matches(payload, major=30, minor=26):
    # BlueZ strips the two-byte Apple company ID (0x004c). iBeacon uses big-endian IDs.
    return (len(payload) >= 23 and payload[:2] == b"\x02\x15" and
            payload[18:22] == major.to_bytes(2, 'big') + minor.to_bytes(2, 'big'))


class Meter:
    def __init__(self, expiry=4.0):
        self.expiry = expiry
        self.window = deque(maxlen=5)
        self.value = -100.
        self.last = float("-inf")
        self.count = 0

    def add(self, rssi, now):
        if not -126 <= rssi <= -1:
            return
        if now-self.last >= 4:
            self.window.clear()
        self.window.append(rssi)
        center = median_high(self.window)
        weight = max(.03, min(.85, 1-exp(-(now-self.last)/.55)))
        self.value = center if len(self.window) == 1 else self.value*(1-weight) + center*weight
        self.last = now
        self.count += 1

    def level(self, now):
        if now-self.last >= self.expiry:
            return 0
        return max(1, min(13, 1 + int((self.value+92)/3.3)))


class Observations:
    """Combine live BlueZ identity + RSSI updates, including split messages.

    An RSSI alone must not revive an expired iBeacon. ManufacturerData events
    from DuplicateData count as fresh frames even if BlueZ omits unchanged RSSI.
    """
    def __init__(self):
        # Linux adapters can coalesce identical advertisements. Allow one
        # discovery refresh without blanking the matrix. Never re-date silence.
        self.meter = Meter(expiry=7.0)
        self.targets = {}
        self.signal = {}
        self.next_cleanup = 0

    def remove(self, path):
        self.targets.pop(path, None)
        self.signal.pop(path, None)

    def update(self, path, props, now, initial=False, invalid=()):
        if initial:
            return  # GetManagedObjects is a cache, not a radio measurement.
        if now >= self.next_cleanup:
            self.next_cleanup = now + 10
            for key, (_, timestamp) in list(self.signal.items()):
                if now-timestamp >= 10:
                    self.remove(key)
            for key, timestamp in list(self.targets.items()):
                if now-timestamp >= 10:
                    self.remove(key)
        if 'ManufacturerData' in invalid:
            self.remove(path)
        if 'RSSI' in invalid:
            self.signal.pop(path, None)
        packet = 'ManufacturerData' in props
        if packet:
            apple = props['ManufacturerData'].value.get(0x004c)
            if apple is None or not matches(bytes(apple.value)):
                self.remove(path)
                return
            self.targets[path] = now
        reading = 'RSSI' in props
        if reading:
            rssi = props['RSSI'].value
            if not -126 <= rssi <= -1:
                self.signal.pop(path, None)
                return
            self.signal[path] = (rssi, now)
        if not (packet or reading) or path not in self.signal or path not in self.targets:
            return
        rssi, when = self.signal[path]
        if now-self.targets[path] <= 1.5 and now-when < self.meter.expiry:
            self.signal[path] = (rssi, now)
            self.meter.add(rssi, now)
