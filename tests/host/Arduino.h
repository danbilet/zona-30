#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <array>
#include <string>
#include <functional>
#include <vector>
#include <map>
#include <algorithm>
#include <cerrno>
#include <fcntl.h>
#include <unistd.h>
#include <poll.h>
#include <cassert>
#include <cstdio>
#include <chrono>
static uint32_t clockMs=25;
static bool realTime=false;
inline uint32_t millis(){
  if(!realTime) return clockMs;
  static const auto epoch=std::chrono::steady_clock::now();
  return 25+std::chrono::duration_cast<std::chrono::milliseconds>(
      std::chrono::steady_clock::now()-epoch).count();
}
inline void delay(int ms){if(realTime) usleep(ms*1000);else clockMs+=ms;}
// Only the physical UART is replaced. Compile the real Arduino_RPClite decoder,
// serializer, RPC server and client used by the Zephyr build.
struct Stream {
  int fd=-1, starts=0;
  void begin(int baud){assert(baud==115200);++starts;}
  int available(){struct pollfd f={fd,POLLIN,0};return fd>=0 && ::poll(&f,1,0)>0 && (f.revents&POLLIN);}
  void setTimeout(int){}
  size_t readBytes(uint8_t *b, size_t n){
    auto r=::read(fd,b,n);return r>0?r:0;
  }
  size_t write(const uint8_t* b,size_t n){
    if(fd<0) return n;
    auto r=::write(fd,b,n);return r>0?r:0;
  }
  void flush(){}
};
static Stream hostPort;
#define ARDUINO_ROUTER_SERIAL hostPort
