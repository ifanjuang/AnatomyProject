#include "SplatHandCapture.h"
#include <initializer_list>
#include "Serialization/Archive.h"
#include "HAL/FileManager.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"

namespace
{
TSharedPtr<FJsonValue> Null() { return MakeShared<FJsonValueNull>(); }

TSharedPtr<FJsonValue> Numbers(std::initializer_list<double> Values)
{
    TArray<TSharedPtr<FJsonValue>> A;
    for (double V:Values) A.Add(MakeShared<FJsonValueNumber>(V));
    return MakeShared<FJsonValueArray>(MoveTemp(A));
}

TSharedPtr<FJsonValue> EncodeHand(const FXRHandTrackingState& S,float Scale)
{
    if (!S.bValid || S.TrackingStatus!=ETrackingStatus::Tracked ||
        S.HandKeyLocations.Num()!=26 || !FMath::IsFinite(Scale) || Scale<=0)
        return Null();
    TArray<TSharedPtr<FJsonValue>> Joints;
    for (int32 I=0;I<26;++I)
    {
        const FVector P=S.HandKeyLocations[I]/Scale;
        if (P.ContainsNaN()) { Joints.Add(Null()); continue; }
        auto J=MakeShared<FJsonObject>();
        // UE X-forward/Y-right/Z-up LH -> X-right/Y-up/-Z-forward RH.
        J->SetField(TEXT("p"),Numbers({P.Y,P.Z,-P.X}));
        TSharedPtr<FJsonValue> Rotation=Null();
        if (S.HandKeyRotations.IsValidIndex(I))
        {
            FQuat Q=S.HandKeyRotations[I];
            if (!Q.ContainsNaN() && Q.SizeSquared()>1e-8)
            {
                Q.Normalize();
                // Under a reflected basis the quaternion vector is det(B)*B*v.
                Rotation=Numbers({-Q.Y,-Q.Z,Q.X,Q.W});
            }
        }
        J->SetField(TEXT("q"),Rotation);
        TSharedPtr<FJsonValue> Radius=Null();
        if (S.HandKeyRadii.IsValidIndex(I))
        {
            const double R=S.HandKeyRadii[I]/Scale;
            if (FMath::IsFinite(R)&&R>0&&R<=.05) Radius=MakeShared<FJsonValueNumber>(R);
        }
        J->SetField(TEXT("r"),Radius);
        Joints.Add(MakeShared<FJsonValueObject>(J));
    }
    auto H=MakeShared<FJsonObject>();
    H->SetStringField(TEXT("source"),TEXT("runtime_unclassified"));
    H->SetArrayField(TEXT("joints"),Joints);
    return MakeShared<FJsonValueObject>(H);
}
}

bool FSplatHandCapture::WriteLine(const FString& Line)
{
    if (!Archive) return false;
    const FString Record=Line+TEXT("\n");
    FTCHARToUTF8 Utf8(*Record);
    Archive->Serialize(const_cast<ANSICHAR*>(Utf8.Get()),Utf8.Length());
    return !Archive->IsError();
}

bool FSplatHandCapture::Start(const FString& Path)
{
    Stop();
    Archive.Reset(IFileManager::Get().CreateFileWriter(*Path,FILEWRITE_NoReplaceExisting));
    Seq=0; LastNs=-1; Epoch=0;
    if (!WriteLine(TEXT("{\"schema\":\"gs.xr_hand_capture.v1\",\"space\":\"capture_world\",\"basis\":\"right_handed_y_up\",\"units\":\"m\"}")))
    { Stop(); return false; }
    return true;
}

void FSplatHandCapture::Stop()
{
    if (Archive) { Archive->Close(); Archive.Reset(); }
}

bool FSplatHandCapture::Record(const FXRHandTrackingState& Left,const FXRHandTrackingState& Right,
                              double Seconds,float Scale)
{
    if (!Archive || !FMath::IsFinite(Seconds) || Seconds<0) return false;
    const int64 Ns=static_cast<int64>(Seconds*1e9);
    if (Ns<=LastNs) return true;
    if (LastNs>=0 && Ns-LastNs>100000000) ++Epoch;
    auto F=MakeShared<FJsonObject>();
    F->SetNumberField(TEXT("seq"),static_cast<double>(Seq));
    F->SetNumberField(TEXT("time_ns"),static_cast<double>(Ns));
    F->SetNumberField(TEXT("epoch"),static_cast<double>(Epoch));
    F->SetField(TEXT("left"),EncodeHand(Left,Scale));
    F->SetField(TEXT("right"),EncodeHand(Right,Scale));
    FString Line;
    const auto Writer=TJsonWriterFactory<TCHAR,TCondensedJsonPrintPolicy<TCHAR>>::Create(&Line);
    if (!FJsonSerializer::Serialize(F,Writer) || !WriteLine(Line)) { Stop(); return false; }
    ++Seq; LastNs=Ns;
    if (Seq%60==0) Archive->Flush();
    return true;
}
