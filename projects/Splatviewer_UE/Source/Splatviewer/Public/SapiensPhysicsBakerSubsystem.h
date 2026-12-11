#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Tickable.h"
#include "SapiensPhysicsBakerSubsystem.generated.h"

UENUM(BlueprintType)
enum class ESapiensPhysicsBakerState : uint8
{
    Idle,
    PreparingGpu,
    Starting,
    Running,
    Cancelling,
    Succeeded,
    Failed,
    Cancelled
};

USTRUCT(BlueprintType)
struct FSapiensPhysicsBakerLaunchConfig
{
    GENERATED_BODY()

    // Absolute path to sphysics-bake.exe, python.exe, or another launcher.
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics")
    FString Executable;

    // Optional arguments inserted before the quoted job path.
    // Example for python.exe: -m sphysics.cli
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics")
    FString ArgumentsBeforeJob;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics")
    FString JobJsonPath;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics")
    FString WorkingDirectory;

    // When enabled, StartBake only requests GPU release. Call ConfirmGpuReadyAndLaunch
    // after renderer/OpenXR resources that may compete for VRAM are actually released.
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics")
    bool bRequireGpuReleaseHandshake = true;
};

USTRUCT(BlueprintType)
struct FSapiensPhysicsTaskStatus
{
    GENERATED_BODY()

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString Name;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString Phase;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString State;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString LastMessage;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    float Progress = -1.0f;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    int32 Index = -1;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    bool bCached = false;
};

USTRUCT(BlueprintType)
struct FSapiensPhysicsBakerStatus
{
    GENERATED_BODY()

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    ESapiensPhysicsBakerState State = ESapiensPhysicsBakerState::Idle;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString CurrentTask;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString CurrentPhase;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString ManifestPath;

    // Transitional "best available" asset path: Physics when present, otherwise Appearance.
    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString RuntimeAssetPath;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString AppearanceAssetPath;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString PhysicsAssetPath;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    FString Error;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    float TaskProgress = -1.0f;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    float OverallProgress = -1.0f;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    int32 CompletedTasks = 0;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    int32 TotalTasks = 0;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    int64 GpuFreeBytes = -1;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    int64 GpuTotalBytes = -1;

    UPROPERTY(BlueprintReadOnly, Category="Sapiens Physics")
    int32 ProcessId = 0;
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(
    FSapiensPhysicsBakerStatusEvent,
    const FSapiensPhysicsBakerStatus&,
    Status
);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(
    FSapiensPhysicsBakerLogEvent,
    const FString&,
    Line
);
DECLARE_DYNAMIC_MULTICAST_DELEGATE(FSapiensPhysicsGpuLifecycleEvent);

UCLASS()
class SPLATVIEWER_API USapiensPhysicsBakerSubsystem
    : public UGameInstanceSubsystem
    , public FTickableGameObject
{
    GENERATED_BODY()

public:
    virtual void Deinitialize() override;

    virtual void Tick(float DeltaTime) override;
    virtual TStatId GetStatId() const override;
    virtual bool IsTickable() const override { return true; }
    virtual bool IsTickableWhenPaused() const override { return true; }

    UFUNCTION(BlueprintCallable, Category="Sapiens Physics")
    bool StartBake(const FSapiensPhysicsBakerLaunchConfig& Config);

    // Completes the explicit GPU-release handshake and actually creates the child process.
    UFUNCTION(BlueprintCallable, Category="Sapiens Physics")
    bool ConfirmGpuReadyAndLaunch();

    UFUNCTION(BlueprintCallable, Category="Sapiens Physics")
    bool CancelBake();

    UFUNCTION(BlueprintPure, Category="Sapiens Physics")
    bool IsBusy() const;

    UFUNCTION(BlueprintPure, Category="Sapiens Physics")
    FSapiensPhysicsBakerStatus GetBakerStatus() const { return Status; }

    UFUNCTION(BlueprintPure, Category="Sapiens Physics")
    TArray<FSapiensPhysicsTaskStatus> GetTaskStatuses() const;

    UFUNCTION(BlueprintPure, Category="Sapiens Physics")
    FString GetFullLog() const { return FullLog; }

    UFUNCTION(BlueprintCallable, Category="Sapiens Physics")
    void CopyFullLogToClipboard() const;

    UPROPERTY(BlueprintAssignable, Category="Sapiens Physics")
    FSapiensPhysicsBakerStatusEvent OnStatusChanged;

    UPROPERTY(BlueprintAssignable, Category="Sapiens Physics")
    FSapiensPhysicsBakerLogEvent OnLogLine;

    // Listener must release optional GPU-heavy resources then call ConfirmGpuReadyAndLaunch.
    UPROPERTY(BlueprintAssignable, Category="Sapiens Physics")
    FSapiensPhysicsGpuLifecycleEvent OnGpuReleaseRequested;

    // Fired once after success/failure/cancellation when a release handshake was armed.
    UPROPERTY(BlueprintAssignable, Category="Sapiens Physics")
    FSapiensPhysicsGpuLifecycleEvent OnGpuRestoreRequested;

private:
    bool LaunchPending();
    void DrainPipe();
    void ConsumeOutput(const FString& Chunk);
    void HandleLine(const FString& Line);
    void HandleProtocolEvent(const FString& JsonPayload);
    void MarkTaskFinished(const FString& TaskName, bool bCached);
    void FinalizeProcess(int32 ReturnCode);
    void CloseProcessHandles();
    void ResetForNewRun();
    void RestoreGpuIfNeeded();
    void BroadcastStatus();
    void FailBeforeLaunch(const FString& Message);

    FSapiensPhysicsBakerLaunchConfig PendingConfig;
    FSapiensPhysicsBakerStatus Status;
    TMap<FString, FSapiensPhysicsTaskStatus> Tasks;

    FProcHandle ProcessHandle;
    uint32 ProcessId = 0;
    void* ReadPipe = nullptr;
    void* WritePipe = nullptr;

    FString PipeBuffer;
    FString FullLog;

    int32 CurrentTaskIndex = -1;
    bool bSawJobComplete = false;
    bool bCancelRequested = false;
    bool bGpuLifecycleArmed = false;
};
