#pragma once
#include <Arduino_RPClite.h>

// Same serial transport and MessagePack protocol as RouterBridge. Poll one
// decoder from loop(), so unplugged/old Routers cannot strand a worker thread.
class PanelRouter {
  enum Phase { Cold, Resetting, Registering, Online, Backoff };
  Phase phase=Cold;
  SerialTransport transport;
  RPCClient client;
  RPCServer server;
  uint32_t started=0, pending=0;
  bool bound=false;
  static constexpr const char *route="zonaMeter13";

  void reset(uint32_t now) {
    started=now;
    phase=client.send_rpc("$/reset",pending) ? Resetting : Backoff;
  }
  void advertise(uint32_t now) {
    started=now;
    phase=client.send_rpc("$/register",pending,MsgPack::str_t(route)) ? Registering : Backoff;
  }
public:
  explicit PanelRouter(Stream &port):transport(port),client(transport),server(transport){}
  void begin(int (*callback)(int)) {
    if (bound) return;
    bound=client && server && server.bind(route,callback);
    if (bound) reset(millis());
  }
  void poll(uint32_t now, uint32_t lastBeat) {
    if (!bound) return;
    server.run();
    if (phase==Online) {
      // A restarted Router loses the registration. Allow a new host to connect.
      if (now-started>=6000 && now-lastBeat>=6000) reset(now);
    } else if (phase==Backoff) {
      if (now-started>=1500) reset(now);
    } else if (phase==Resetting || phase==Registering) {
      RpcError error;
      bool ok=false;
      const bool replied=client.get_response(pending,ok,error);
      if (!replied && now-started<1500) return;
      if (!replied) client.cancel(pending);
      if (phase==Resetting) {
        // Older routers may not implement reset. Registration is authoritative.
        advertise(now);
      } else {
        phase=(replied && ok && error.code==NO_ERR) ? Online : Backoff;
        started=now;
      }
    }
  }
};
