#include "SplatViewFrame.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Misc/App.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "RenderingThread.h"
#include "RHIGPUReadback.h"
#include "Algo/StableSort.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatViewFrameRDGTest,
    "Splatviewer.Physics.RDGViewFrame",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

static bool RunViewFrameFixture(FAutomationTestBase& Test,bool bSorted)
{
    if (!FApp::CanEverRender() || GMaxRHIFeatureLevel<ERHIFeatureLevel::SM6)
    {
        Test.AddError(TEXT("RDG qualification requires a real SM6 rendering device; do not use -NullRHI"));
        return false;
    }
    struct FResult
    {
        FString Error;
        bool bContract=false;
        TArray<uint32> Keys[2];
        TArray<uint32> Values[2];
        uint32 Counts[2]={0,0};
    } Result;
    ENQUEUE_RENDER_COMMAND(SplatLabViewFrameQualification)(
        [&Result,bSorted](FRHICommandListImmediate& RHICmdList)
    {
        constexpr uint32 N=257;
        FSplatFaceResources Resources;
        TArray<int32> Owners;
        Owners.Init(-1,N); Owners[0]=0; Owners[256]=0;
        FString& Error=Result.Error;
        if (bSorted && !FSplatViewFrame::SupportsRadix_RenderThread())
        { Error=TEXT("Radix qualification requires the pinned bridge and supported SM6 RHI"); return; }
        if (!Resources.Begin_RenderThread(RHICmdList,1,Owners,1,Error)) return;

        FSplatPackedRest Rest;
        Rest.BindingId=Resources.GetBindingId_RenderThread(1);
        Rest.Generation=1; Rest.SplatCount=N;
        {
            TArray<uint16> Pos;
            Pos.Init(0,3*N); Pos[3]=65535;
            const TArray<FVector4f> Mins={FVector4f(0,0,10,0),FVector4f(-60,0,30,0)};
            const TArray<FVector4f> Maxs={FVector4f(100,0,10,0),FVector4f(-60,0,30,0)};
            FRDGBuilder Graph(RHICmdList);
            FRDGBufferRef PB=Graph.CreateBuffer(FRDGBufferDesc::CreateBufferDesc(sizeof(uint16),Pos.Num()),TEXT("SplatLab.TestPacked"));
            FRDGBufferRef LB=Graph.CreateBuffer(FRDGBufferDesc::CreateStructuredDesc(sizeof(FVector4f),2),TEXT("SplatLab.TestMins"));
            FRDGBufferRef HB=Graph.CreateBuffer(FRDGBufferDesc::CreateStructuredDesc(sizeof(FVector4f),2),TEXT("SplatLab.TestMaxs"));
            Graph.QueueBufferUpload(PB,Pos.GetData(),Pos.Num()*sizeof(uint16),ERDGInitialDataFlags::None);
            Graph.QueueBufferUpload(LB,Mins.GetData(),2*sizeof(FVector4f),ERDGInitialDataFlags::None);
            Graph.QueueBufferUpload(HB,Maxs.GetData(),2*sizeof(FVector4f),ERDGInitialDataFlags::None);
            Graph.QueueBufferExtraction(PB,&Rest.Positions);
            Graph.QueueBufferExtraction(LB,&Rest.ChunkMins);
            Graph.QueueBufferExtraction(HB,&Rest.ChunkMaxs);
            Graph.Execute();
        }
        TArray<FSplatFaceFrame> Faces={
            {FVector4f(0,0,0,1),FVector4f(0,0,.5f,0),
            FVector4f(1,0,0,0),FVector4f(0,1,0,0),FVector4f(0,0,1,0)}
        };
        FSplatFrameTransform Transform;
        if (!Resources.Submit_RenderThread(RHICmdList,1,1,Faces,Transform,Error)) return;
        FSplatViewFrame Family;
        const FMatrix44f Placement=FMatrix44f::Identity;
        FSplatPackedRest WrongRest=Rest; WrongRest.BindingId=FGuid::NewGuid();
        FString ExpectedError;
        bool bContract=!Family.Latch_RenderThread(Resources,1,1,WrongRest,Placement,2,ExpectedError);
        if (!Family.Latch_RenderThread(Resources,1,1,Rest,Placement,2,Error)) return;
        FSplatFaceSnapshot First;
        bContract=Family.GetSnapshot_RenderThread(First) && bContract;
        for (int32 Eye=0;Eye<2;++Eye)
        {
            // Advance mechanics BETWEEN the eye graphs. The family must retain
            // the first frame; a newly acquired step must not leak into eye 1.
            if (Eye==1)
            {
                Faces[0].CurrentOrigin.Z=1.f;
                if (!Resources.Submit_RenderThread(RHICmdList,1,2,Faces,Transform,Error)) return;
                bContract=!Family.Latch_RenderThread(Resources,1,2,Rest,Placement,2,ExpectedError) && bContract;
            }
            FRHIGPUBufferReadback KeyReadback(TEXT("SplatLab.TestKeys"));
            FRHIGPUBufferReadback ValueReadback(TEXT("SplatLab.TestValues"));
            FRHIGPUBufferReadback CountReadback(TEXT("SplatLab.TestCount"));
            {
                FRDGBuilder Graph(RHICmdList);
                FSplatViewDepthKeys Out,Duplicate;
                // Proper row-vector view rotation: view Z = local X.
                FMatrix44f View=FMatrix44f::Identity;
                View.M[0][0]=0.f; View.M[0][2]=1.f;
                View.M[2][0]=-1.f; View.M[2][2]=0.f;
                View.M[3][2]=20.f*Eye;
                if (bSorted)
                {
                    FSplatSortedDepth Sorted;
                    if (!Family.AddSortedDepth_RenderThread(Graph,Eye,View,Sorted,Error)) return;
                    bContract=Family.MatchesSorted_RenderThread(Graph,Eye,View,Sorted) &&
                        !Family.MatchesSorted_RenderThread(Graph,1-Eye,View,Sorted) && bContract;
                    FSplatSortedDepth Wrong=Sorted; Wrong.CountBuffer=Sorted.Sorted.Keys;
                    bContract=!Family.MatchesSorted_RenderThread(Graph,Eye,View,Wrong) && bContract;
                    AddEnqueueCopyPass(Graph,&CountReadback,Sorted.CountBuffer,sizeof(uint32));
                    Out=Sorted.Sorted;
                }
                else if (!Family.AddDepthKeys_RenderThread(Graph,Eye,View,Out,Error)) return;
                bContract=Family.Matches_RenderThread(Graph,Eye,View,Out) &&
                    !Family.Matches_RenderThread(Graph,1-Eye,View,Out) &&
                    !Family.AddDepthKeys_RenderThread(Graph,Eye,View,Duplicate,ExpectedError) && bContract;
                FSplatViewDepthKeys Stale=Out; Stale.Ticket.Step++;
                bContract=!Family.Matches_RenderThread(Graph,Eye,View,Stale) && bContract;
                FMatrix44f WrongView=View; WrongView.M[3][2]+=1.f;
                bContract=!Family.Matches_RenderThread(Graph,Eye,WrongView,Out) && bContract;
                bContract=Out.Ticket.Step==1 && Out.Ticket.BindingId==Rest.BindingId && bContract;
                AddEnqueueCopyPass(Graph,&KeyReadback,Out.Keys,N*sizeof(uint32));
                AddEnqueueCopyPass(Graph,&ValueReadback,Out.Values,N*sizeof(uint32));
                Graph.Execute();
            }
            RHICmdList.BlockUntilGPUIdle();
            RHICmdList.ImmediateFlush(EImmediateFlushType::FlushRHIThread);
            if (!KeyReadback.IsReady() || !ValueReadback.IsReady())
            { Error=TEXT("Depth key readback unavailable"); return; }
            Result.Keys[Eye].SetNumUninitialized(N);
            Result.Values[Eye].SetNumUninitialized(N);
            const void* Data=KeyReadback.Lock(N*sizeof(uint32));
            if (!Data) { Error=TEXT("Key readback failed"); return; }
            FMemory::Memcpy(Result.Keys[Eye].GetData(),Data,N*sizeof(uint32)); KeyReadback.Unlock();
            Data=ValueReadback.Lock(N*sizeof(uint32));
            if (!Data) { Error=TEXT("Value readback failed"); return; }
            FMemory::Memcpy(Result.Values[Eye].GetData(),Data,N*sizeof(uint32)); ValueReadback.Unlock();
            if (bSorted)
            {
                if (!CountReadback.IsReady()) { Error=TEXT("Count readback unavailable"); return; }
                Data=CountReadback.Lock(sizeof(uint32));
                if (!Data) { Error=TEXT("Count readback failed"); return; }
                FMemory::Memcpy(&Result.Counts[Eye],Data,sizeof(uint32)); CountReadback.Unlock();
            }
        }
        FSplatFaceSnapshot Last;
        Result.bContract=Family.GetSnapshot_RenderThread(Last) &&
            Last.BindingId==First.BindingId && Last.Step==1 && Last.AffineRows==First.AffineRows && bContract;
        Resources.Reset_RenderThread();
    });
    FlushRenderingCommands();
    if (!Result.Error.IsEmpty()) { Test.AddError(Result.Error); return false; }
    Test.TestTrue(TEXT("Family identity, view identity and latched frame"),Result.bContract);
    const auto Key=[](float Z)
    {
        if (Z<=0) return MAX_uint32;
        float Negative=-Z; uint32 Bits;
        FMemory::Memcpy(&Bits,&Negative,sizeof(Bits)); return ~Bits;
    };
    for (int32 Eye=0;Eye<2;++Eye)
    {
        if (Result.Keys[Eye].Num()!=257 || Result.Values[Eye].Num()!=257)
        { Test.AddError(TEXT("Unexpected readback size")); return false; }
        if (bSorted)
        {
            TArray<uint32> ExpectedKeys,ExpectedIds;
            ExpectedKeys.Init(Key(20.f*Eye),257);
            ExpectedKeys[0]=Key(50.f+20.f*Eye);
            ExpectedKeys[1]=Key(100.f+20.f*Eye);
            ExpectedKeys[256]=Key(-10.f+20.f*Eye);
            for (uint32 I=0;I<257;++I) ExpectedIds.Add(I);
            Algo::StableSort(ExpectedIds,[&](uint32 A,uint32 B){return ExpectedKeys[A]<ExpectedKeys[B];});
            Test.TestTrue(TEXT("Stable sorted payloads"),ExpectedIds==Result.Values[Eye]);
            bool bKeys=true;
            for (int32 I=0;I<257;++I) bKeys=bKeys && Result.Keys[Eye][I]==ExpectedKeys[ExpectedIds[I]];
            Test.TestTrue(TEXT("All 32 bits and sentinel suffix"),bKeys);
            Test.TestEqual(TEXT("Usable center prefix"),Result.Counts[Eye],Eye==0?2u:257u);
            continue;
        }
        Test.TestEqual(TEXT("Bound center"),Result.Keys[Eye][0],Key(50.f+20.f*Eye));
        Test.TestEqual(TEXT("Unbound center"),Result.Keys[Eye][1],Key(100.f+20.f*Eye));
        Test.TestEqual(TEXT("Behind-camera sentinel"),Result.Keys[Eye][2],Key(20.f*Eye));
        Test.TestEqual(TEXT("Second packed chunk"),Result.Keys[Eye][256],Key(-10.f+20.f*Eye));
        Test.TestTrue(TEXT("Far to near order"),Result.Keys[Eye][1]<Result.Keys[Eye][0]);
        bool bIDs=true;
        for (int32 I=0;I<257;++I) bIDs=bIDs && Result.Values[Eye][I]==static_cast<uint32>(I);
        Test.TestTrue(TEXT("Packed values preserve identity"),bIDs);
    }
    return true;
}

bool FSplatViewFrameRDGTest::RunTest(const FString& Parameters)
{
    return RunViewFrameFixture(*this,false);
}

#if defined(SPLATLAB_WITH_GUWINSTON_RADIX) && SPLATLAB_WITH_GUWINSTON_RADIX
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatViewRadixRDGTest,
    "Splatviewer.Physics.RDGViewRadix",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSplatViewRadixRDGTest::RunTest(const FString& Parameters)
{
    return RunViewFrameFixture(*this,true);
}
#endif
#endif
