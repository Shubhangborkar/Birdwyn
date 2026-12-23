#!/usr/bin/env python3
"""Minimal Google Cast sender - no extra libraries needed.

  python3 cast.py play <url> [title]   # play a video/HLS URL on the TV
  python3 cast.py stop                 # close the player on the TV
  python3 cast.py status               # show what the TV's cast receiver is running

Speaks the Cast v2 protocol directly: TLS to port 8009, length-prefixed
protobuf CastMessage frames carrying JSON payloads.
"""
import json, os, socket, ssl, struct, sys, time


def _tv_ip():
    """TV_IP from the environment or from birdwyn.env in the repository root."""
    if os.environ.get("TV_IP"):
        return os.environ["TV_IP"]
    try:
        for line in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "birdwyn.env")):
            k, _, v = line.split(" #", 1)[0].partition("=")
            if k.strip() == "TV_IP":
                return v.strip().strip('"\'')
    except OSError:
        pass
    return ""


TV = _tv_ip()
APP = "CC1AD845"  # Google's Default Media Receiver
NS_CONN = "urn:x-cast:com.google.cast.tp.connection"
NS_HEART = "urn:x-cast:com.google.cast.tp.heartbeat"
NS_RECV = "urn:x-cast:com.google.cast.receiver"
NS_MEDIA = "urn:x-cast:com.google.cast.media"


def _varint(n):
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def _field(num, val):
    if isinstance(val, int):
        return _varint(num << 3) + _varint(val)
    data = val.encode()
    return _varint(num << 3 | 2) + _varint(len(data)) + data


def encode(src, dst, ns, payload):
    msg = (_field(1, 0) + _field(2, src) + _field(3, dst) + _field(4, ns)
           + _field(5, 0) + _field(6, json.dumps(payload)))
    return struct.pack(">I", len(msg)) + msg


def decode(buf):
    out, i = {}, 0
    while i < len(buf):
        key, shift = 0, 0
        while True:
            b = buf[i]; i += 1
            key |= (b & 0x7F) << shift; shift += 7
            if not b & 0x80:
                break
        num, wt = key >> 3, key & 7
        if wt == 0:
            v, shift = 0, 0
            while True:
                b = buf[i]; i += 1
                v |= (b & 0x7F) << shift; shift += 7
                if not b & 0x80:
                    break
            out[num] = v
        elif wt == 2:
            ln, shift = 0, 0
            while True:
                b = buf[i]; i += 1
                ln |= (b & 0x7F) << shift; shift += 7
                if not b & 0x80:
                    break
            out[num] = buf[i:i + ln]; i += ln
        else:
            raise ValueError("unexpected wire type")
    return out


class Cast:
    def __init__(self, host=TV):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # TVs use self-signed certs
        self.s = ctx.wrap_socket(socket.create_connection((host, 8009), timeout=10))
        self.req = 0
        self.send("receiver-0", NS_CONN, {"type": "CONNECT"})

    def send(self, dst, ns, payload, src="sender-0"):
        self.s.sendall(encode(src, dst, ns, payload))

    def request(self, dst, ns, payload):
        self.req += 1
        payload["requestId"] = self.req
        self.send(dst, ns, payload)
        return self.req

    def recv(self):
        hdr = self._read(4)
        m = decode(self._read(struct.unpack(">I", hdr)[0]))
        ns = m.get(4, b"").decode()
        data = json.loads(m.get(6, b"{}").decode() or "{}")
        if ns == NS_HEART and data.get("type") == "PING":
            self.send(m.get(2, b"").decode(), NS_HEART, {"type": "PONG"})
            return self.recv()
        return ns, data

    def _read(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.s.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("TV closed the connection")
            buf += chunk
        return buf

    def wait(self, pred, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            ns, data = self.recv()
            if pred(ns, data):
                return data
        raise TimeoutError("no answer from the TV")

    def status(self):
        rid = self.request("receiver-0", NS_RECV, {"type": "GET_STATUS"})
        return self.wait(lambda ns, d: d.get("type") == "RECEIVER_STATUS")["status"]

    def play(self, url, title="Birdwyn", loop=False):
        self.request("receiver-0", NS_RECV, {"type": "LAUNCH", "appId": APP})
        st = self.wait(lambda ns, d: d.get("type") == "RECEIVER_STATUS" and any(
            a.get("appId") == APP and a.get("transportId") for a in d["status"].get("applications", [])))
        app = next(a for a in st["status"]["applications"] if a.get("appId") == APP)
        tid = app["transportId"]
        self.send(tid, NS_CONN, {"type": "CONNECT"})
        path = url.split("?", 1)[0].lower()
        if ".m3u8" in url:
            ctype, stype = "application/x-mpegURL", "LIVE"
        elif path.endswith(".mp3"):
            ctype, stype = "audio/mpeg", "BUFFERED"
        elif path.endswith(".wav"):
            ctype, stype = "audio/wav", "BUFFERED"
        elif path.endswith((".jpg", ".jpeg")):
            ctype, stype = "image/jpeg", "NONE"
        elif path.endswith(".png"):
            ctype, stype = "image/png", "NONE"
        elif path.endswith(".mp4"):
            ctype, stype = "video/mp4", "BUFFERED"
        else:
            ctype, stype = "video/mp4", "LIVE"
        media = {"contentId": url, "contentType": ctype, "streamType": stype,
                 "metadata": {"metadataType": 0, "title": title}}
        if ".m3u8" in url and "mp4" in url.split("?", 1)[-1].split("&"):
            # go2rtc's "&mp4" HLS uses fMP4 segments; the receiver must be told.
            media["hlsSegmentFormat"] = "fmp4"
            media["hlsVideoSegmentFormat"] = "fmp4"
        if loop:  # a one-item queue set to repeat: the clip plays over and over
            self.request(tid, NS_MEDIA, {"type": "QUEUE_LOAD", "repeatMode": "REPEAT_SINGLE", "startIndex": 0,
                                         "items": [{"media": media, "autoplay": True, "preloadTime": 5}]})
        else:
            self.request(tid, NS_MEDIA, {"type": "LOAD", "autoplay": True, "media": media})
        d = self.wait(lambda ns, d: ns == NS_MEDIA and d.get("type") in
                      ("MEDIA_STATUS", "LOAD_FAILED", "LOAD_CANCELLED", "INVALID_REQUEST"))
        if d.get("type") != "MEDIA_STATUS":
            return d.get("type"), d
        if stype == "NONE":  # still image: shown as soon as it loads
            return "SHOWN", d
        # Wait briefly for the player to actually start.
        end = time.time() + 20
        while time.time() < end:
            states = [x.get("playerState") for x in d.get("status", [])]
            if "PLAYING" in states or "BUFFERING" in states:
                return states[0], d
            d = self.wait(lambda ns, d: ns == NS_MEDIA, timeout=end - time.time())
            if d.get("type") == "LOAD_FAILED":
                return "LOAD_FAILED", d
        return "NO_START", d

    def stop(self):
        apps = self.status().get("applications", [])
        for a in apps:
            if a.get("appId") == APP:
                self.request("receiver-0", NS_RECV, {"type": "STOP", "sessionId": a["sessionId"]})
                return True
        return False


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    c = Cast()
    if cmd == "status":
        st = c.status()
        print("volume:", st.get("volume"))
        for a in st.get("applications", []):
            print("app:", a.get("displayName"), a.get("appId"), a.get("statusText"))
    elif cmd == "play":
        state, d = c.play(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "Birdwyn")
        print("result:", state)
        if state not in ("PLAYING", "BUFFERING"):
            print(json.dumps(d)[:600])
    elif cmd == "stop":
        print("stopped" if c.stop() else "nothing of ours was playing")
