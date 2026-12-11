#pragma once
#include "CoreMinimal.h"
#include "HeadMountedDisplayTypes.h"

// Local, opt-in JSONL diagnostics. No network or automatic recording.
class FSplatHandCapture
{
public:
    bool Start(const FString& Path);
    void Stop();
    void Discontinuity() { ++Epoch; }
    bool Record(const FXRHandTrackingState& Left,const FXRHandTrackingState& Right,
                double Seconds,float WorldToMeters);
    bool IsRecording() const { return Archive.IsValid(); }
private:
    bool WriteLine(const FString& Line);
    TUniquePtr<FArchive> Archive;
    int64 Seq=0, LastNs=-1, Epoch=0;
};
