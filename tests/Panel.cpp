#include <cassert>
#include <cstdint>
#include <cstring>
#include <algorithm>
#include <cstdio>
#include "host/Arduino.h"
static uint8_t pressedKeys=0;
static bool stickDown=false, connected=true;
int constrain(int value,int lo,int hi){return std::clamp(value,lo,hi);}
struct Arduino_LED_Matrix {void begin(){} void setGrayscaleBits(int){} void draw(uint8_t*){}};
struct ModulinoButtons {
  bool begin(){return connected;}
  bool read(uint8_t *out,int n){for(int i=0;i<n;++i)out[i]=(pressedKeys>>i)&1; return true;}
  void setLeds(bool,bool,bool){}
};
struct ModulinoJoystick {bool begin(){return connected;}void update(){}bool isPressed(){return stickDown;}};
struct ModulinoMovement {bool begin(){return connected;}bool update(){return true;}float getX(){return 0.3f;}float getY(){return -0.5f;}};
struct Bus {void beginTransmission(int){}int endTransmission(){return connected?0:1;}void begin(){}} Wire1,Modulino;

#include "../firmware/Zona30/Zona30.ino"
int lit(){return std::count_if(frame,frame+104,[](int b){return b!=0;});}
void run(int ms,int level){for(int i=0;i<ms;i+=35){zonaMeter(level);loop();}}
void verifyScale(int level) {
  for(int y=0;y<8;++y) for(int x=0;x<13;++x)
    assert(frame[13*y+x] == (x<level ? 255 : 0));
}
void replayTrace() {
  auto file=fopen("tests/trace.csv","r");
  assert(file);
  char line[80];
  assert(fgets(line,sizeof(line),file)!=nullptr);
  unsigned count=0;
  while(fgets(line,sizeof(line),file)) {
    int level;
    assert(sscanf(line,"%*[^,],%d",&level)==1);
    // Only the radio drives the matrix throughout the walk.
    run(500,level);
    if(level) verifyScale(level);
    else assert(lit()==1);
    count++;
  }
  fclose(file);
  assert(count>100);
  printf("PASS: %u logged readings with no buttons, with%s modules\n",
         count,connected?"":"out");
}
int main(int argc,char** argv){
  if (argc==3 && !strcmp(argv[1],"--router")) {
    realTime=true;
    hostPort.fd=std::atoi(argv[2]);
    setup();
    // Integration harness: the parent can press A+C and inspect the frame.
    fcntl(STDIN_FILENO,F_SETFL,O_NONBLOCK);
    int lastLit=-1;
    while(true) {
      unsigned char state=0;
      if (::read(STDIN_FILENO,&state,1)==1) pressedKeys=state;
      loop();
      const int count=lit();
      if(count!=lastLit){
        printf("%d\n",count);fflush(stdout);lastLit=count;
      }
    }
  }
  connected=argc==1;
  setup();assert(hardware==(connected?7:0));
  assert(zonaMeter(13)==-1); // require host handshake
  assert(zonaMeter(HELLO)==(connected?39:32));
  run(35,5);verifyScale(5);
  run(1500,0); assert(lit()==1);
  for(int n=1;n<=13;n++){run(35,n);verifyScale(n);}
  for(int n=13;n>0;n--){run(35,n);verifyScale(n);}
  replayTrace();
  run(35,14);assert(lit()==13);
  run(35,8);delay(3650);loop();assert(lit()==13);
  assert(zonaMeter(HELLO)==(connected?39:32));
  if(!connected){puts("PASS: module-free matrix");return 0;}
  // A tap must never interrupt the search, even on a change of strength.
  for(int button:{1,2,8}){
    pressedKeys=button&3;stickDown=(button==8);
    run(280,5);verifyScale(5);
    pressedKeys=0;stickDown=false;
    run(35,9);verifyScale(9);
  }
  pressedKeys=1;run(525,5);assert(lit()==5);
  pressedKeys=0;run(35,8);verifyScale(8);
  pressedKeys=2;run(525,5);run(11200,9);
  assert(lit()==3*(5+9));pressedKeys=0;run(35,9);verifyScale(9);
  stickDown=true;run(525,9);assert(lit()!=9*8);
  stickDown=false;run(35,3);verifyScale(3);
  pressedKeys=4;run(80,0);assert(greeting && lit()>1);
  pressedKeys=0;run(6600,8);assert(!greeting);verifyScale(8);
  pressedKeys=5;run(350,9);pressedKeys=4;run(35,9);
  assert(!greeting); verifyScale(9);
  // No host: never show the confirmation frame, never leave a delayed request.
  delay(5000);
  pressedKeys=5;
  for (int i=0;i<130;++i) loop();
  assert(lit()==13 && zonaMeter(ACCEPT_HALT)==-1);
  assert(zonaMeter(HELLO)==39);
  run(5000,8);assert(zonaMeter(8)==7);
  pressedKeys=0;run(70,8);
  pressedKeys=5;run(3700,9);assert(zonaMeter(9)==7);run(520,5);
  assert(zonaMeter(5)==15 && lit()!=22);
  delay(3200);loop();assert(zonaMeter(ACCEPT_HALT)==-1);
  pressedKeys=0;run(70,9);pressedKeys=5;run(4200,8);
  assert(zonaMeter(8)==15);
  assert(zonaMeter(ACCEPT_HALT)==23);
  loop();assert(lit()==22);
  assert(zonaMeter(ACCEPT_HALT)==-1);
  // A Linux-only reboot must not turn a held chord into a new halt.
  assert(zonaMeter(HELLO)==39);
  run(6000,5);assert(zonaMeter(5)==7);
  pressedKeys=0;run(70,9);verifyScale(9);
  pressedKeys=5;run(4200,9);assert(zonaMeter(9)==15);
  assert(zonaMeter(HELLO)==39);run(5000,9);assert(zonaMeter(9)==7);
  assert(hostPort.starts==1);
  puts("PASS: taps, diagnostics, greeting, halt ACK, expiry, held chord on Linux reboot, one UART init");
}
