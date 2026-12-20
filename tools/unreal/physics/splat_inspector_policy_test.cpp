#include "SplatInspectorPolicy.h"
#include <cassert>
#include <climits>
#include <iostream>

int main() {
 using namespace SplatviewerUI;
 assert(!CanStepFrame(false,false,0,1,1));
 assert(CanStepFrame(true,false,0,3,1));
 assert(!CanStepFrame(true,false,0,3,-1));
 assert(!CanStepFrame(true,true,1,3,1));
 assert(!CanStepFrame(true,false,-1,3,1));
 assert(!CanStepFrame(true,false,2,3,1));
 assert(CanStepFrame(true,false,2,3,-1));
 assert(!CanStepFrame(true,false,1,3,INT_MAX));
 assert(!CanStepFrame(true,false,INT_MAX,INT_MAX,1));
 bool Enabled[]={false,true,false,true};
 assert(FirstEnabled(Enabled,4)==1);
 assert(NextEnabled(Enabled,4,1,1)==3);
 assert(NextEnabled(Enabled,4,3,1)==1);
 assert(NextEnabled(Enabled,4,1,-1)==3);
 assert(CanActivate(Enabled,4,1,1,true));
 assert(!CanActivate(Enabled,4,1,1,false));
 // A foreground request disables the previous action. Even if another action
 // is now enabled, a stale click must not execute it.
 Enabled[1]=false;
 assert(!CanActivate(Enabled,4,1,1,true));
 assert(!CanActivate(Enabled,4,1,3,true));
 assert(NextEnabled(Enabled,4,1,1)==3);
 Enabled[3]=false;
 assert(FirstEnabled(Enabled,4)==-1);
 assert(NextEnabled(Enabled,4,3,1)==3);
 assert(!CanActivate(Enabled,4,3,3,true));
 std::cout << "inspector policy scenarios passed\n";
}
