#pragma once
#include "CoreMinimal.h"
#include "HeadMountedDisplayTypes.h"

struct FSplatHandCapsule
{
    int32 Id=INDEX_NONE;
    FVector A=FVector::ZeroVector;
    FVector B=FVector::ZeroVector;
    float Radius=0; // Unreal world units, normally centimeters
};

struct FSplatTrackedHand
{
    TArray<FSplatHandCapsule> Capsules;
    bool bPinched=false;
    void Update(const FXRHandTrackingState& State, bool bRight, float WorldToMeters);
};
