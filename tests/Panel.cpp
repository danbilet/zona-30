#include <cassert>
#include <cstdint>
#include <cstring>
#include <algorithm>
#include <cstdio>
static uint32_t clockMs=25;
static uint8_t pressedKeys=0;
static bool stickDown=false, connected=true;
uint32_t millis(){return clockMs;}
void delay(int ms){clockMs+=ms;}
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
struct Router {bool begin(){return true;} bool provide(const char*,int(*)(int)){return true;}} Bridge;
#include "../firmware/Zona30/Zona30.ino"
int lit(){return std::count_if(frame,frame+104,[](int b){return b!=0;});}
void run(int ms,int level){for(int i=0;i<ms;i+=35){zonaMeter(level);loop();}}
int main(int argc,char**){
  connected=argc==1;
  setup();assert(hardware==(connected?7:0));
  run(1500,0); assert(lit()==1);
  for(int n=1;n<=13;n++){run(35,n);assert(lit()==8*n);}
  run(35,14);assert(lit()==13);
  run(35,8);delay(3650);loop();assert(lit()==13);
  if(!connected){puts("PASS: module-free matrix");return 0;}
  pressedKeys=1;run(35,5);assert(view==1 && lit()==5);
  pressedKeys=0;run(4080,5);assert(view==0);
  pressedKeys=2;run(35,5);pressedKeys=0;run(1000,9);
  assert(view==2 && lit()==3*(5+9)); run(9200,9);assert(view==0);
  pressedKeys=4;run(80,8);assert(view==3);pressedKeys=0;run(6600,8);assert(view==0);
  stickDown=true;run(50,9);assert(view==4);stickDown=false;run(3200,5);assert(view==0);
  pressedKeys=5;run(3700,9);assert(zonaMeter(9)==7);run(520,5);assert(zonaMeter(5)==15);
  puts("PASS: all panel states, buttons, motion, joystick, stale link, halt request");
}
