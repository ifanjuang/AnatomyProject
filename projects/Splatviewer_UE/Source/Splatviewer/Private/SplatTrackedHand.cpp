#include "SplatTrackedHand.h"

namespace
{
constexpr int32 Segments[][2] = {
    {1,2},{2,3},{3,4},{4,5},
    {1,6},{6,7},{7,8},{8,9},{9,10},
    {1,11},{11,12},{12,13},{13,14},{14,15},
    {1,16},{16,17},{17,18},{18,19},{19,20},
    {1,21},{21,22},{22,23},{23,24},{24,25},
    {0,1},{0,7},{0,12},{0,17},{0,22},{7,12},{12,17},{17,22}
};
constexpr int32 Tips[]={5,10,15,20,25};
}

void FSplatTrackedHand::Update(const FXRHandTrackingState& S, bool bRight, float Scale)
{
    Capsules.Reset();
    if (!S.bValid || S.TrackingStatus!=ETrackingStatus::Tracked ||
        S.HandKeyLocations.Num()!=26 || S.HandKeyRadii.Num()!=26 ||
        !FMath::IsFinite(Scale) || Scale<=0)
    {
        bPinched=false;
        return;
    }
    const auto Valid=[&](int32 J)
    {
        const float R=S.HandKeyRadii[J];
        return !S.HandKeyLocations[J].ContainsNaN() && FMath::IsFinite(R) && R>0 && R<=.05f*Scale;
    };
    if (!Valid(0) || !Valid(1)) { bPinched=false; return; }
    const int32 Offset=bRight?100:0;
    for (int32 I=0; I<UE_ARRAY_COUNT(Segments); ++I)
    {
        const int32 A=Segments[I][0], B=Segments[I][1];
        if (!Valid(A)||!Valid(B)) continue;
        const double L=FVector::Distance(S.HandKeyLocations[A],S.HandKeyLocations[B]);
        if (L>1e-5*Scale && L<=.18*Scale)
            Capsules.Add({Offset+I,S.HandKeyLocations[A],S.HandKeyLocations[B],
                          FMath::Max(S.HandKeyRadii[A],S.HandKeyRadii[B])});
    }
    for (int32 I=0; I<UE_ARRAY_COUNT(Tips); ++I)
    {
        const int32 J=Tips[I];
        if (Valid(J) && FVector::Distance(S.HandKeyLocations[J],S.HandKeyLocations[1])<=.30*Scale)
            Capsules.Add({Offset+static_cast<int32>(UE_ARRAY_COUNT(Segments))+I,S.HandKeyLocations[J],
                          S.HandKeyLocations[J],S.HandKeyRadii[J]});
    }
    if (!Valid(5)||!Valid(10)) { bPinched=false; return; }
    if (FVector::Distance(S.HandKeyLocations[5],S.HandKeyLocations[1])>.30*Scale ||
        FVector::Distance(S.HandKeyLocations[10],S.HandKeyLocations[1])>.30*Scale)
    { bPinched=false; return; }
    const double Gap=(FVector::Distance(S.HandKeyLocations[5],S.HandKeyLocations[10])
                      -S.HandKeyRadii[5]-S.HandKeyRadii[10])/Scale;
    bPinched=bPinched ? Gap<.012 : Gap<=.004;
}
