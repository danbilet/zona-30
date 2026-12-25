// Q Boards 1.1.0 auto-includes RouterBridge even in sketches using RPClite
// directly. Override its weak post-loop hook: only PanelRouter owns the UART.
// The sketch yields with delay(35) on every iteration.
void __loopHook() {}
