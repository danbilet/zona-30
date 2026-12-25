// ZONA 30 — Arduino UNO Q. The Linux side sends level 0..13 or 14 (radio unavailable).
#include <Arduino_RouterBridge.h>
#include <Arduino_LED_Matrix.h>
#include <Arduino_Modulino.h>

Arduino_LED_Matrix panel;
ModulinoButtons keys;
ModulinoJoystick stick;
ModulinoMovement motion;
uint8_t frame[104];
volatile uint32_t lastBeat = 0;
volatile int incoming = 14;
volatile int hardware = 0;
volatile bool haltRequested = false;
bool buttonsOK, stickOK, motionOK, linked;
uint32_t viewSince = 0, holdStart = 0, lastLink = 0;
int view = 0, previous = 0, saved = 0, leds = -1;
const uint8_t digits[10][5] = {
  {7,5,5,5,7},{2,6,2,2,7},{7,1,7,4,7},{7,1,7,1,7},{5,5,7,1,1},
  {7,4,7,1,7},{7,4,7,5,7},{7,1,2,2,2},{7,5,7,5,7},{7,5,7,1,7}
};

// RPC response is the three-bit hardware mask. Bit 3 requests a clean halt.
int zonaMeter(int level) {
  incoming = (level >= 0 && level <= 13) ? level : 14;
  lastBeat = millis();
  return hardware | (haltRequested ? 8 : 0);
}
void pixel(int x, int y, int v=255) {
  if (x>=0 && x<13 && y>=0 && y<8) frame[y*13+x]=v;
}
void number(int n) {
  for(int d=0;d<2;d++) for(int r=0;r<5;r++) for(int c=0;c<3;c++)
    if(digits[d ? n%10 : n/10][r] & (4>>c)) pixel(3+d*4+c,1+r);
}
void heart() {
  const uint16_t glyph[]={0x066,0x0ff,0x0ff,0x07e,0x03c,0x018};
  for(int y=0;y<6;y++) for(int x=0;x<8;x++) if(glyph[y] & (1<<x)) pixel(2+x,y+1);
}
void columns(int n,int top,int bottom) {
  for(int x=0;x<n;x++) for(int y=top;y<=bottom;y++) pixel(x,y);
}
void setLamps(int value) {
  if (buttonsOK && leds!=value) {keys.setLeds(value&1,value&2,value&4); leds=value;}
}
void mode(int next) {view=next;viewSince=millis();}
void setup() {
  panel.begin();
  panel.setGrayscaleBits(8);
  number(30);panel.draw(frame);
  Modulino.begin();
  buttonsOK=keys.begin();
  stickOK=stick.begin();
  Wire1.beginTransmission(0x6a);
  motionOK=(Wire1.endTransmission()==0) && motion.begin();
  hardware=(buttonsOK?1:0)|(stickOK?2:0)|(motionOK?4:0);
  setLamps(7);
  linked=Bridge.begin() && Bridge.provide("zonaMeter",zonaMeter);
  lastLink=millis();
  mode(5);
}
void loop() {
  uint32_t t=millis();
  if (!linked && t-lastLink>3000) {
    lastLink=t;
    linked=Bridge.begin() && Bridge.provide("zonaMeter",zonaMeter);
  }
  int level=incoming;
  if (int32_t(t-lastBeat)>3500) level=14;
  int pressed=0;
  if(buttonsOK) {
    uint8_t b[3]={};
    if(keys.read(b,3)) pressed=(b[0]==1?1:0)|(b[1]==1?2:0)|(b[2]==1?4:0);
  }
  if(stickOK) {
    stick.update();
    if(stick.isPressed()) pressed|=8;
  }
  const int edge=pressed & ~previous;
  previous=pressed;
  const bool chord=(pressed&5)==5;
  if (chord) {
    if(!holdStart) holdStart=t;
    if(t-holdStart>=4000) haltRequested=true;
  } else {
    holdStart=0;
    if(edge&1) mode(1);
    if(edge&2) { saved=level<=13 ? level : 0; mode(2); }
    if(edge&4) mode(3);
    if(edge&8) mode(4);
  }
  uint32_t age=millis()-viewSince;
  if ((view==1 && age>=4000) || (view==2 && age>=10000) ||
      (view==3 && age>=6500) || (view==4 && age>=3000) ||
      (view==5 && age>=1450)) view=0;
  memset(frame,0,sizeof(frame));
  int lamps = (level>0 && level<=13) ? (level>=10 ? 7 : level>=6 ? 3 : 1) : 0;
  if(haltRequested || chord) {
    lamps=0;
    if(haltRequested) {
      for(int x=3;x<=9;x++){pixel(x,1);pixel(x,6);}
      for(int y=2;y<6;y++){pixel(3,y);pixel(9,y);}
    } else columns(1+(t-holdStart)/320,3,4);
  } else if(view==1) {
    // Tilt test for four seconds. The marker is not a compass.
    int x=6,y=3;
    if(motionOK && motion.update()) {
      x=constrain(6+(int)(motion.getX()*7),1,11);
      y=constrain(3+(int)(motion.getY()*5),1,6);
    }
    pixel(x,y);pixel(x-1,y,90);pixel(x+1,y,90);pixel(x,y+1,90);pixel(x,y-1,90);
    lamps=1;
  } else if(view==3 || view==5) {
    if((age/1100)%2==0) number(30);else heart();
    lamps=(age/250)%2?7:0;
  } else if(level==14) {
    for(int k=0;k<7;k++){pixel(3+k,k);pixel(9-k,k);}
    lamps=0;
  } else if(view==2) {
    columns(saved,0,2);columns(level,5,7);lamps=2;
    if(!level) pixel((t/140)%13,6);
  } else if(view==4) {
    number(level);
  } else if(level==0) {
    int pos=(t/120)%24;
    pixel(pos<=12?pos:24-pos,3);
  } else {
    columns(level,0,7);
    if(level>10 && (t/350)%2) for(int x=0;x<level;x++) pixel(x,0,20);
  }
  panel.draw(frame);
  setLamps(lamps);
  delay(35);
}
