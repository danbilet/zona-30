"""Radio protocol and smoothing, shared by offline tests and the board."""
from statistics import median_high
from collections import deque
from math import exp


def matches(payload, major=30, minor=26):
    # BlueZ strips the two-byte Apple company ID (0x004c). iBeacon uses big-endian IDs.
    return (len(payload) >= 23 and payload[:2] == b"\x02\x15" and
            payload[18:22] == major.to_bytes(2, 'big') + minor.to_bytes(2, 'big'))


class Meter:
    def __init__(self):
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
        if now-self.last >= 4:
            return 0
        return max(1, min(13, 1 + int((self.value+92)/3.3)))


class Observations:
    """Combine asynchronous BlueZ RSSI and manufacturer updates. Cache no names."""
    def __init__(self):
        self.meter = Meter()
        self.targets = set()
        self.signal = {}

    def remove(self, path):
        self.targets.discard(path)
        self.signal.pop(path, None)

    def update(self, path, props, now, initial=False, invalid=()):
        for key in invalid:
            if key == 'RSSI':
                self.signal.pop(path, None)
            elif key == 'ManufacturerData':
                self.targets.discard(path)
        if 'RSSI' in props and not initial:
            self.signal[path] = (props['RSSI'].value, now)
        if 'ManufacturerData' in props:
            apple = props['ManufacturerData'].value.get(0x004c)
            if apple is not None and matches(bytes(apple.value)):
                self.targets.add(path)
            else:
                self.targets.discard(path)
        if path not in self.targets or initial or path not in self.signal:
            return
        rssi, when = self.signal[path]
        if 'RSSI' in props or ('ManufacturerData' in props and now-when < 4):
            # With DuplicateData, live frames can arrive with unchanged RSSI.
            self.signal[path] = (rssi, now)
            self.meter.add(rssi, now)
