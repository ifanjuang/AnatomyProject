#include "SplatFaceResources.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Misc/App.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "RenderingThread.h"
#include "RHIGPUReadback.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatFaceRDGTest,
    "Splatviewer.Physics.RDGFaceTransport",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSplatFaceRDGTest::RunTest(const FString& Parameters)
{
    if (!FApp::CanEverRender() || GMaxRHIFeatureLevel<ERHIFeatureLevel::SM6)
    {
        AddError(TEXT("RDG qualification requires a real SM6 rendering device; do not use -NullRHI"));
        return false;
    }

    struct FResult
    {
        FString Error;
        bool bLifecycle = false;
        TArray<FVector4f> Rows;
        TArray<uint32> Valid;
        TArray<int32> Owners;
        TArray<FVector4f> HeldRows;
        TArray<uint32> HeldStates;
    } Result;

    ENQUEUE_RENDER_COMMAND(SplatLabRDGQualification)(
        [&Result](FRHICommandListImmediate& RHICmdList)
    {
        FSplatFaceResources Resources;
        const TArray<int32> OwnerIds={1,-1,0,2};
        const TArray<uint32> Regions={0,1,2,1};
        const FVector4f O(1,2,3,1), C(1,2,3,0);
        const FVector4f X(1,0,0,0),Y(0,1,0,0),Z(0,0,1,0);
        TArray<FSplatFaceFrame> Faces={
            {O,C,X,Y,Z},
            {O,FVector4f(1.2f,2,3,0),X,Y,Z},
            {O,C,-X,Y,Z},
            {O,C,FVector4f(1,.25f,0,0),Y,Z}
        };
        FSplatFrameTransform Transform;
        Transform.Scale=2.f;
        Transform.Translation=FVector3f(.1f,.2f,.3f);
        Transform.RotationRows[0]=FVector3f(0,-1,0);
        Transform.RotationRows[1]=FVector3f(1,0,0);
        FString Error;
        if (!Resources.Begin_RenderThread(RHICmdList,1,OwnerIds,Faces.Num(),Error,Regions) ||
            !Resources.Submit_RenderThread(RHICmdList,1,1,Faces,Transform,Error))
        {
            Result.Error=Error; Resources.Reset_RenderThread(); return;
        }

        FSplatFaceSnapshot First, Wrong;
        if (!Resources.Acquire_RenderThread(1,1,First) ||
            Resources.Acquire_RenderThread(2,1,Wrong) ||
            Resources.Submit_RenderThread(RHICmdList,1,1,Faces,Transform,Error))
        {
            Result.Error=TEXT("Invalid first frame or generation/step guard");
            Resources.Reset_RenderThread(); return;
        }
        // Verify the first snapshot remains immutable across later submission.
        Faces[1].CurrentOrigin.X=1.4f;
        // Face 3 has positive unit determinant but unacceptable anisotropy.
        // Its entire coupled region (faces 1 and 3) must hold the prior frame.
        Faces[3].GradientRow0=FVector4f(100,0,0,0);
        Faces[3].GradientRow1=FVector4f(0,.01f,0,0);
        if (!Resources.Submit_RenderThread(RHICmdList,1,2,Faces,Transform,Error))
        {
            Result.Error=Error; Resources.Reset_RenderThread(); return;
        }
        FSplatFaceSnapshot Second;
        if (!Resources.Acquire_RenderThread(1,2,Second))
        {
            Result.Error=TEXT("Second frame unavailable"); Resources.Reset_RenderThread(); return;
        }
        Result.bLifecycle=!Resources.Acquire_RenderThread(1,1,Wrong) &&
            First.Owners==Second.Owners && First.AffineRows!=Second.AffineRows;
        FSplatFrameTransform Changed=Transform; Changed.Scale=3.f;
        Result.bLifecycle=Result.bLifecycle &&
            !Resources.Submit_RenderThread(RHICmdList,1,3,Faces,Changed,Error);
        Resources.Reset_RenderThread();
        Result.bLifecycle=Result.bLifecycle && !Resources.Acquire_RenderThread(1,2,Wrong) &&
            !Resources.Begin_RenderThread(RHICmdList,1,OwnerIds,Faces.Num(),Error);

        // Qualification only. No readback or GPU idle wait in production path.
        FRHIGPUBufferReadback RowsReadback(TEXT("SplatLab.RowsReadback"));
        FRHIGPUBufferReadback ValidReadback(TEXT("SplatLab.ValidReadback"));
        FRHIGPUBufferReadback OwnersReadback(TEXT("SplatLab.OwnersReadback"));
        FRHIGPUBufferReadback HeldRowsReadback(TEXT("SplatLab.HeldRowsReadback"));
        FRHIGPUBufferReadback HeldStatesReadback(TEXT("SplatLab.HeldStatesReadback"));
        FRDGBuilder GraphBuilder(RHICmdList);
        const uint32 RowBytes=First.FaceCount*3*sizeof(FVector4f);
        const uint32 ValidBytes=First.FaceCount*sizeof(uint32);
        const uint32 OwnerBytes=First.SplatCount*sizeof(int32);
        AddEnqueueCopyPass(GraphBuilder,&RowsReadback,GraphBuilder.RegisterExternalBuffer(First.AffineRows),RowBytes);
        AddEnqueueCopyPass(GraphBuilder,&ValidReadback,GraphBuilder.RegisterExternalBuffer(First.ValidFaces),ValidBytes);
        AddEnqueueCopyPass(GraphBuilder,&OwnersReadback,GraphBuilder.RegisterExternalBuffer(First.Owners),OwnerBytes);
        AddEnqueueCopyPass(GraphBuilder,&HeldRowsReadback,GraphBuilder.RegisterExternalBuffer(Second.AffineRows),RowBytes);
        AddEnqueueCopyPass(GraphBuilder,&HeldStatesReadback,GraphBuilder.RegisterExternalBuffer(Second.FaceStates),ValidBytes);
        GraphBuilder.Execute();
        RHICmdList.BlockUntilGPUIdle();
        RHICmdList.ImmediateFlush(EImmediateFlushType::FlushRHIThread);
        if (!RowsReadback.IsReady() || !ValidReadback.IsReady() || !OwnersReadback.IsReady() || !HeldRowsReadback.IsReady() || !HeldStatesReadback.IsReady())
        {
            Result.Error=TEXT("GPU qualification readback not ready"); return;
        }
        Result.Rows.SetNumUninitialized(First.FaceCount*3);
        Result.Valid.SetNumUninitialized(First.FaceCount);
        Result.Owners.SetNumUninitialized(First.SplatCount);
        const void* Data=RowsReadback.Lock(RowBytes);
        if (!Data) { Result.Error=TEXT("Row readback failed"); return; }
        FMemory::Memcpy(Result.Rows.GetData(),Data,RowBytes); RowsReadback.Unlock();
        Data=ValidReadback.Lock(ValidBytes);
        if (!Data) { Result.Error=TEXT("Validity readback failed"); return; }
        FMemory::Memcpy(Result.Valid.GetData(),Data,ValidBytes); ValidReadback.Unlock();
        Data=OwnersReadback.Lock(OwnerBytes);
        if (!Data) { Result.Error=TEXT("Owner readback failed"); return; }
        FMemory::Memcpy(Result.Owners.GetData(),Data,OwnerBytes); OwnersReadback.Unlock();
        Result.HeldRows.SetNumUninitialized(Second.FaceCount*3);
        Result.HeldStates.SetNumUninitialized(Second.FaceCount);
        Data=HeldRowsReadback.Lock(RowBytes);
        if (!Data) { Result.Error=TEXT("Held row readback failed"); return; }
        FMemory::Memcpy(Result.HeldRows.GetData(),Data,RowBytes); HeldRowsReadback.Unlock();
        Data=HeldStatesReadback.Lock(ValidBytes);
        if (!Data) { Result.Error=TEXT("Held state readback failed"); return; }
        FMemory::Memcpy(Result.HeldStates.GetData(),Data,ValidBytes); HeldStatesReadback.Unlock();
    });
    FlushRenderingCommands();

    if (!Result.Error.IsEmpty())
    {
        AddError(Result.Error); return false;
    }
    TestTrue(TEXT("Generation, step, reset and snapshot lifetime"),Result.bLifecycle);
    TestTrue(TEXT("Exact packed owner buffer"),Result.Owners==TArray<int32>({1,-1,0,2}));
    TestTrue(TEXT("Valid faces including rejected reflection"),Result.Valid==TArray<uint32>({1,1,0,1}));
    if (Result.Rows.Num()!=12) { AddError(TEXT("Unexpected affine row count")); return false; }
    const FVector4f IdentityRows[]={FVector4f(1,0,0,0),FVector4f(0,1,0,0),FVector4f(0,0,1,0)};
    for (int32 I=0; I<3; ++I)
    {
        TestTrue(TEXT("Exact rest identity"),Result.Rows[I]==IdentityRows[I]);
        TestTrue(TEXT("Invalid face identity fallback"),Result.Rows[6+I]==IdentityRows[I]);
    }
    // Camera X translation .2 locked m -> inverse rotation Y=-.1 source m -> UE Z=+10 cm.
    TestTrue(TEXT("Immutable first-frame translation"),FMath::IsNearlyEqual(Result.Rows[5].W,10.f,1.e-3f));
    TestTrue(TEXT("Shear transformed to source UE axes"),FMath::IsNearlyEqual(Result.Rows[11].Y,.25f,1.e-5f));
    TestTrue(TEXT("Coupled regions hold together; first-frame invalid stays unqualified"),Result.HeldStates==TArray<uint32>({1,2,0,2}));
    TestTrue(TEXT("Held region preserves previous transforms"),Result.HeldRows==Result.Rows);
    return true;
}
#endif
