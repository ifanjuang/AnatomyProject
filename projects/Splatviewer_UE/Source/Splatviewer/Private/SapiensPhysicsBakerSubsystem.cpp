#include "SapiensPhysicsBakerSubsystem.h"

#include "Dom/JsonObject.h"
#include "HAL/PlatformApplicationMisc.h"
#include "HAL/PlatformProcess.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace
{
constexpr TCHAR ProtocolPrefix[] = TEXT("SPHYSICS_EVENT=");

bool TryNumber(const TSharedPtr<FJsonObject>& Object, const TCHAR* Field, double& Out)
{
    return Object.IsValid() && Object->TryGetNumberField(Field, Out);
}

FString QuoteArgument(const FString& Value)
{
    FString Escaped = Value;
    Escaped.ReplaceInline(TEXT("\""), TEXT("\\\""));
    return FString::Printf(TEXT("\"%s\""), *Escaped);
}
}

void USapiensPhysicsBakerSubsystem::Deinitialize()
{
    if (ProcessHandle.IsValid())
    {
        bCancelRequested = true;
        FPlatformProcess::TerminateProc(ProcessHandle, true);
    }
    CloseProcessHandles();
    RestoreGpuIfNeeded();
    Super::Deinitialize();
}

TStatId USapiensPhysicsBakerSubsystem::GetStatId() const
{
    RETURN_QUICK_DECLARE_CYCLE_STAT(USapiensPhysicsBakerSubsystem, STATGROUP_Tickables);
}

bool USapiensPhysicsBakerSubsystem::IsBusy() const
{
    return Status.State == ESapiensPhysicsBakerState::PreparingGpu
        || Status.State == ESapiensPhysicsBakerState::Starting
        || Status.State == ESapiensPhysicsBakerState::Running
        || Status.State == ESapiensPhysicsBakerState::Cancelling;
}

bool USapiensPhysicsBakerSubsystem::StartBake(const FSapiensPhysicsBakerLaunchConfig& Config)
{
    if (IsBusy())
    {
        return false;
    }

    ResetForNewRun();
    PendingConfig = Config;

    if (PendingConfig.Executable.IsEmpty())
    {
        FailBeforeLaunch(TEXT("Baker executable is empty"));
        return false;
    }
    if (PendingConfig.JobJsonPath.IsEmpty())
    {
        FailBeforeLaunch(TEXT("Baker job JSON path is empty"));
        return false;
    }

    PendingConfig.JobJsonPath = FPaths::ConvertRelativePathToFull(PendingConfig.JobJsonPath);
    if (!FPaths::FileExists(PendingConfig.JobJsonPath))
    {
        FailBeforeLaunch(FString::Printf(TEXT("Baker job JSON does not exist: %s"), *PendingConfig.JobJsonPath));
        return false;
    }

    if (!PendingConfig.WorkingDirectory.IsEmpty())
    {
        PendingConfig.WorkingDirectory = FPaths::ConvertRelativePathToFull(PendingConfig.WorkingDirectory);
    }

    if (PendingConfig.bRequireGpuReleaseHandshake)
    {
        bGpuLifecycleArmed = true;
        Status.State = ESapiensPhysicsBakerState::PreparingGpu;
        BroadcastStatus();
        OnGpuReleaseRequested.Broadcast();
        return true;
    }

    return LaunchPending();
}

bool USapiensPhysicsBakerSubsystem::ConfirmGpuReadyAndLaunch()
{
    if (Status.State != ESapiensPhysicsBakerState::PreparingGpu)
    {
        return false;
    }
    return LaunchPending();
}

bool USapiensPhysicsBakerSubsystem::LaunchPending()
{
    Status.State = ESapiensPhysicsBakerState::Starting;
    BroadcastStatus();

    if (!FPlatformProcess::CreatePipe(ReadPipe, WritePipe))
    {
        FailBeforeLaunch(TEXT("Could not create stdout pipe for Sapiens Physics Baker"));
        RestoreGpuIfNeeded();
        return false;
    }

    FString Params = PendingConfig.ArgumentsBeforeJob.TrimStartAndEnd();
    if (!Params.IsEmpty())
    {
        Params += TEXT(" ");
    }
    Params += QuoteArgument(PendingConfig.JobJsonPath);

    const TCHAR* WorkDir = PendingConfig.WorkingDirectory.IsEmpty()
        ? nullptr
        : *PendingConfig.WorkingDirectory;

    ProcessHandle = FPlatformProcess::CreateProc(
        *PendingConfig.Executable,
        *Params,
        false,  // detached
        true,   // hidden
        true,   // really hidden
        &ProcessId,
        0,
        WorkDir,
        WritePipe
    );

    if (!ProcessHandle.IsValid())
    {
        CloseProcessHandles();
        FailBeforeLaunch(FString::Printf(
            TEXT("Could not launch Sapiens Physics Baker: %s %s"),
            *PendingConfig.Executable,
            *Params
        ));
        RestoreGpuIfNeeded();
        return false;
    }

    Status.ProcessId = static_cast<int32>(ProcessId);
    Status.State = ESapiensPhysicsBakerState::Running;
    BroadcastStatus();
    return true;
}

bool USapiensPhysicsBakerSubsystem::CancelBake()
{
    if (Status.State == ESapiensPhysicsBakerState::PreparingGpu)
    {
        bCancelRequested = true;
        Status.State = ESapiensPhysicsBakerState::Cancelled;
        BroadcastStatus();
        RestoreGpuIfNeeded();
        return true;
    }

    if (Status.State != ESapiensPhysicsBakerState::Running
        && Status.State != ESapiensPhysicsBakerState::Starting)
    {
        return false;
    }

    bCancelRequested = true;
    Status.State = ESapiensPhysicsBakerState::Cancelling;
    BroadcastStatus();

    if (ProcessHandle.IsValid())
    {
        // KillTree=true is important because Marigold's official infer.py launches
        // its evaluator as a child process.
        FPlatformProcess::TerminateProc(ProcessHandle, true);
    }
    return true;
}

void USapiensPhysicsBakerSubsystem::Tick(float DeltaTime)
{
    (void)DeltaTime;

    if (!ProcessHandle.IsValid())
    {
        return;
    }

    DrainPipe();

    if (!FPlatformProcess::IsProcRunning(ProcessHandle))
    {
        // Drain once more after process exit so the tail of stdout is not lost.
        DrainPipe();

        if (!PipeBuffer.IsEmpty())
        {
            HandleLine(PipeBuffer);
            PipeBuffer.Reset();
        }

        int32 ReturnCode = -1;
        FPlatformProcess::GetProcReturnCode(ProcessHandle, &ReturnCode);
        FinalizeProcess(ReturnCode);
    }
}

void USapiensPhysicsBakerSubsystem::DrainPipe()
{
    if (!ReadPipe)
    {
        return;
    }

    const FString Chunk = FPlatformProcess::ReadPipe(ReadPipe);
    if (!Chunk.IsEmpty())
    {
        ConsumeOutput(Chunk);
    }
}

void USapiensPhysicsBakerSubsystem::ConsumeOutput(const FString& Chunk)
{
    PipeBuffer += Chunk;

    int32 Newline = INDEX_NONE;
    while (PipeBuffer.FindChar(TEXT('\n'), Newline))
    {
        FString Line = PipeBuffer.Left(Newline);
        PipeBuffer.RightChopInline(Newline + 1, EAllowShrinking::No);
        Line.RemoveFromEnd(TEXT("\r"));
        HandleLine(Line);
    }
}

void USapiensPhysicsBakerSubsystem::HandleLine(const FString& Line)
{
    FullLog += Line;
    FullLog += LINE_TERMINATOR;

    if (Line.StartsWith(ProtocolPrefix))
    {
        HandleProtocolEvent(Line.Mid(UE_ARRAY_COUNT(ProtocolPrefix) - 1));
        return;
    }

    if (!Line.IsEmpty())
    {
        OnLogLine.Broadcast(Line);
    }
}

void USapiensPhysicsBakerSubsystem::HandleProtocolEvent(const FString& JsonPayload)
{
    TSharedPtr<FJsonObject> Object;
    const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(JsonPayload);
    if (!FJsonSerializer::Deserialize(Reader, Object) || !Object.IsValid())
    {
        OnLogLine.Broadcast(FString::Printf(TEXT("[protocol parse error] %s"), *JsonPayload));
        return;
    }

    FString Event;
    if (!Object->TryGetStringField(TEXT("event"), Event))
    {
        return;
    }

    FString TaskName;
    Object->TryGetStringField(TEXT("task"), TaskName);

    auto GetOrCreateTask = [this](const FString& Name) -> FSapiensPhysicsTaskStatus&
    {
        FSapiensPhysicsTaskStatus& Task = Tasks.FindOrAdd(Name);
        if (Task.Name.IsEmpty())
        {
            Task.Name = Name;
        }
        return Task;
    };

    if (Event == TEXT("job_start"))
    {
        double Count = 0.0;
        if (TryNumber(Object, TEXT("task_count"), Count))
        {
            Status.TotalTasks = FMath::Max(0, static_cast<int32>(Count));
        }
    }
    else if (Event == TEXT("task_plan"))
    {
        double Index = -1.0;
        double Total = 0.0;
        TryNumber(Object, TEXT("index"), Index);
        TryNumber(Object, TEXT("total"), Total);
        CurrentTaskIndex = static_cast<int32>(Index);
        if (Total > 0.0)
        {
            Status.TotalTasks = static_cast<int32>(Total);
        }
        Status.CurrentTask = TaskName;
        Status.CurrentPhase.Reset();
        Status.TaskProgress = 0.0f;

        FSapiensPhysicsTaskStatus& Task = GetOrCreateTask(TaskName);
        Task.Index = CurrentTaskIndex;
        Task.State = TEXT("planned");
        Task.Progress = 0.0f;
    }
    else if (Event == TEXT("task_cached"))
    {
        FSapiensPhysicsTaskStatus& Task = GetOrCreateTask(TaskName);
        Task.bCached = true;
        MarkTaskFinished(TaskName, true);
    }
    else if (Event == TEXT("worker_start"))
    {
        FSapiensPhysicsTaskStatus& Task = GetOrCreateTask(TaskName);
        Task.State = TEXT("running");
        Status.CurrentTask = TaskName;
    }
    else if (Event == TEXT("phase"))
    {
        FString Phase;
        Object->TryGetStringField(TEXT("phase"), Phase);
        double Progress = -1.0;
        TryNumber(Object, TEXT("progress"), Progress);

        Status.CurrentTask = TaskName;
        Status.CurrentPhase = Phase;
        Status.TaskProgress = Progress >= 0.0 ? static_cast<float>(FMath::Clamp(Progress, 0.0, 1.0)) : -1.0f;

        FSapiensPhysicsTaskStatus& Task = GetOrCreateTask(TaskName);
        Task.State = TEXT("running");
        Task.Phase = Phase;
        Task.Progress = Status.TaskProgress;

        if (Status.TotalTasks > 0 && CurrentTaskIndex >= 0 && Status.TaskProgress >= 0.0f)
        {
            Status.OverallProgress = FMath::Clamp(
                (static_cast<float>(CurrentTaskIndex) + Status.TaskProgress)
                    / static_cast<float>(Status.TotalTasks),
                0.0f,
                1.0f
            );
        }
    }
    else if (Event == TEXT("vram"))
    {
        double FreeBytes = -1.0;
        double TotalBytes = -1.0;
        if (TryNumber(Object, TEXT("free_bytes"), FreeBytes))
        {
            Status.GpuFreeBytes = static_cast<int64>(FreeBytes);
        }
        if (TryNumber(Object, TEXT("total_bytes"), TotalBytes))
        {
            Status.GpuTotalBytes = static_cast<int64>(TotalBytes);
        }
    }
    else if (Event == TEXT("log"))
    {
        FString Message;
        if (Object->TryGetStringField(TEXT("message"), Message))
        {
            if (!TaskName.IsEmpty())
            {
                GetOrCreateTask(TaskName).LastMessage = Message;
            }
            OnLogLine.Broadcast(Message);
        }
    }
    else if (Event == TEXT("task_complete"))
    {
        MarkTaskFinished(TaskName, false);
    }
    else if (Event == TEXT("worker_exit"))
    {
        double ReturnCode = 0.0;
        if (TryNumber(Object, TEXT("returncode"), ReturnCode) && ReturnCode != 0.0 && !TaskName.IsEmpty())
        {
            FSapiensPhysicsTaskStatus& Task = GetOrCreateTask(TaskName);
            Task.State = TEXT("failed");
        }
    }
    else if (Event == TEXT("job_failed"))
    {
        double ReturnCode = -1.0;
        TryNumber(Object, TEXT("returncode"), ReturnCode);
        Status.Error = TaskName.IsEmpty()
            ? FString::Printf(TEXT("Baker task failed (return code %.0f)"), ReturnCode)
            : FString::Printf(TEXT("%s failed (return code %.0f)"), *TaskName, ReturnCode);
    }
    else if (Event == TEXT("job_complete"))
    {
        bSawJobComplete = true;
        Object->TryGetStringField(TEXT("manifest"), Status.ManifestPath);
        Object->TryGetStringField(TEXT("appearance_asset"), Status.AppearanceAssetPath);
        Object->TryGetStringField(TEXT("physics_asset"), Status.PhysicsAssetPath);
        Object->TryGetStringField(TEXT("runtime_asset"), Status.RuntimeAssetPath);

        if (Status.RuntimeAssetPath.IsEmpty())
        {
            Status.RuntimeAssetPath = !Status.PhysicsAssetPath.IsEmpty()
                ? Status.PhysicsAssetPath
                : Status.AppearanceAssetPath;
        }

        Status.OverallProgress = 1.0f;
        Status.TaskProgress = 1.0f;
    }

    BroadcastStatus();
}

void USapiensPhysicsBakerSubsystem::MarkTaskFinished(const FString& TaskName, bool bCached)
{
    if (TaskName.IsEmpty())
    {
        return;
    }

    FSapiensPhysicsTaskStatus& Task = Tasks.FindOrAdd(TaskName);
    if (Task.Name.IsEmpty())
    {
        Task.Name = TaskName;
    }

    const bool bWasFinished = Task.State == TEXT("complete") || Task.State == TEXT("cached");
    Task.State = bCached ? TEXT("cached") : TEXT("complete");
    Task.bCached = bCached;
    Task.Progress = 1.0f;

    if (!bWasFinished)
    {
        ++Status.CompletedTasks;
    }

    if (Status.TotalTasks > 0)
    {
        Status.OverallProgress = FMath::Clamp(
            static_cast<float>(Status.CompletedTasks) / static_cast<float>(Status.TotalTasks),
            0.0f,
            1.0f
        );
    }
}

void USapiensPhysicsBakerSubsystem::FinalizeProcess(int32 ReturnCode)
{
    CloseProcessHandles();

    if (bCancelRequested)
    {
        Status.State = ESapiensPhysicsBakerState::Cancelled;
    }
    else if (ReturnCode == 0 && bSawJobComplete)
    {
        Status.State = ESapiensPhysicsBakerState::Succeeded;
        Status.OverallProgress = 1.0f;
    }
    else
    {
        Status.State = ESapiensPhysicsBakerState::Failed;
        if (Status.Error.IsEmpty())
        {
            Status.Error = ReturnCode == 0
                ? TEXT("Baker exited without a job_complete protocol event")
                : FString::Printf(TEXT("Baker process exited with code %d"), ReturnCode);
        }
    }

    Status.ProcessId = 0;
    BroadcastStatus();
    RestoreGpuIfNeeded();
}

void USapiensPhysicsBakerSubsystem::CloseProcessHandles()
{
    if (ProcessHandle.IsValid())
    {
        FPlatformProcess::CloseProc(ProcessHandle);
        ProcessHandle.Reset();
    }

    if (ReadPipe || WritePipe)
    {
        FPlatformProcess::ClosePipe(ReadPipe, WritePipe);
        ReadPipe = nullptr;
        WritePipe = nullptr;
    }

    ProcessId = 0;
}

void USapiensPhysicsBakerSubsystem::ResetForNewRun()
{
    CloseProcessHandles();
    Status = FSapiensPhysicsBakerStatus();
    Tasks.Reset();
    PipeBuffer.Reset();
    FullLog.Reset();
    CurrentTaskIndex = -1;
    bSawJobComplete = false;
    bCancelRequested = false;
    bGpuLifecycleArmed = false;
}

void USapiensPhysicsBakerSubsystem::RestoreGpuIfNeeded()
{
    if (!bGpuLifecycleArmed)
    {
        return;
    }
    bGpuLifecycleArmed = false;
    OnGpuRestoreRequested.Broadcast();
}

void USapiensPhysicsBakerSubsystem::BroadcastStatus()
{
    OnStatusChanged.Broadcast(Status);
}

void USapiensPhysicsBakerSubsystem::FailBeforeLaunch(const FString& Message)
{
    Status.State = ESapiensPhysicsBakerState::Failed;
    Status.Error = Message;
    BroadcastStatus();
}

TArray<FSapiensPhysicsTaskStatus> USapiensPhysicsBakerSubsystem::GetTaskStatuses() const
{
    TArray<FSapiensPhysicsTaskStatus> Result;
    Tasks.GenerateValueArray(Result);
    Result.Sort([](const FSapiensPhysicsTaskStatus& A, const FSapiensPhysicsTaskStatus& B)
    {
        if (A.Index != B.Index)
        {
            if (A.Index < 0) return false;
            if (B.Index < 0) return true;
            return A.Index < B.Index;
        }
        return A.Name < B.Name;
    });
    return Result;
}

void USapiensPhysicsBakerSubsystem::CopyFullLogToClipboard() const
{
    FPlatformApplicationMisc::ClipboardCopy(*FullLog);
}
