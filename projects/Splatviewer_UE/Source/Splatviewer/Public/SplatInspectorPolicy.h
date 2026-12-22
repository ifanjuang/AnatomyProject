#pragma once

// Backend-neutral menu logic shared by native UMG and the CPU regression.
// Keep a selected action stable if it becomes disabled during asynchronous
// loading. An explicit navigation action can move to another enabled item.
namespace SplatviewerUI {
inline bool CanStepFrame(bool Sequence,bool Pending,int Index,int Count,int Delta) {
 return Sequence && !Pending && Count>1 && Index>=0 && Index<Count &&
  (Delta==-1?Index>0:Delta==1?Index<Count-1:false);
}
inline int FirstEnabled(const bool* Enabled,int Count) {
 if (Enabled) for (int I=0;I<Count;++I) if (Enabled[I]) return I;
 return -1;
}
inline int NextEnabled(const bool* Enabled,int Count,int Current,int Delta) {
 if (!Enabled || Count<=0 || (Delta!=1&&Delta!=-1)) return -1;
 if (Current<0||Current>=Count) return FirstEnabled(Enabled,Count);
 int I=Current;
 for (int Step=0;Step<Count;++Step) {
  I=Delta==1?(I==Count-1?0:I+1):(I==0?Count-1:I-1);
  if (Enabled[I]) return I;
 }
 return Current;
}
inline bool CanActivate(const bool* Enabled,int Count,int Requested,int Selected,bool Focused) {
 return Focused&&Enabled&&Requested==Selected&&Requested>=0&&Requested<Count&&Enabled[Requested];
}
}
