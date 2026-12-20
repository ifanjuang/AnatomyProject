#pragma once

#include "Commandlets/Commandlet.h"
#include "AnatomyFleshImportCommandlet.generated.h"

UCLASS()
class UAnatomyFleshImportCommandlet : public UCommandlet
{
    GENERATED_BODY()

public:
    UAnatomyFleshImportCommandlet();
    virtual int32 Main(const FString& Params) override;
};
