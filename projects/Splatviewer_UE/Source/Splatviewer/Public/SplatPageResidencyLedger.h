#pragma once
// Backend-neutral, game-thread-owned GPU residency accounting. Intentionally
// standard C++ so the same production policy can be exercised in CPU CI.
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <map>
#include <tuple>
#include <utility>
#include <vector>

namespace SplatviewerStreaming {
using Bytes=std::uint64_t;
using Serial=std::uint64_t;

// Revision is an immutable manifest/asset-revision handle assigned by the
// caller, not a row ID or a guessed correspondence between PLY frames.
struct PageKey {
 std::uint64_t Revision=0;
 std::uint32_t Page=0;
 bool operator<(const PageKey& O) const { return std::tie(Revision,Page)<std::tie(O.Revision,O.Page); }
 bool operator==(const PageKey& O) const { return Revision==O.Revision && Page==O.Page; }
};
struct PageDemand { PageKey Key; Bytes Size=0; };
enum class Priority { Speculative, Demand };
enum class PageState { Absent, Reserved, Uploading, Resident, Retiring };
enum class ReserveResult { Reserved, Resident, Pending, Retiring, Invalid, SizeMismatch, NoCapacity, InFlightLimit };
struct Ticket {
 PageKey Key;
 Serial Id=0;
 explicit operator bool() const { return Id!=0; }
};
struct Reservation { ReserveResult Result=ReserveResult::Invalid; Ticket Token{}; };
struct Snapshot {
 Serial Id=0;
 std::vector<PageKey> Pages; // one shared cut for both eyes; copy before render submission
};
struct Limits {
 Bytes Budget=0;
 Bytes MaxPageBytes=64ull*1024*1024;
 Bytes MaxInFlightBytes=128ull*1024*1024;
 std::size_t MaxInFlightPages=2;
 std::size_t MaxTrackedPages=65536;
};

class PageResidencyLedger {
 struct Entry {
  Bytes Size=0;
  PageState State=PageState::Reserved;
  Priority Class=Priority::Demand;
  Serial Operation=0;
  Serial LastUse=0;
 };
 Limits Config;
 std::map<PageKey,Entry> Entries;
 Bytes Charged=0, InFlight=0;
 std::size_t PendingCount=0;
 Serial LastToken=0, UseClock=0;
 Snapshot Active;
 std::map<PageKey,Bytes> ActiveKeys;
 Serial StagedId=0;
 std::vector<PageDemand> Staged;
 std::map<PageKey,Bytes> StagedKeys;

 static bool Add(Bytes& Total,Bytes Value) {
  if (Value>std::numeric_limits<Bytes>::max()-Total) return false;
  Total+=Value; return true;
 }
 Serial NextToken() {
  if (LastToken==std::numeric_limits<Serial>::max()) return 0;
  return ++LastToken;
 }
 void Touch(Entry& E) {
  if (UseClock<std::numeric_limits<Serial>::max()) ++UseClock;
  E.LastUse=UseClock;
 }
 bool Valid(PageDemand P) const {
  return P.Key.Revision!=0 && P.Size>0 && P.Size<=Config.MaxPageBytes;
 }
 bool Pinned(PageKey K) const { return ActiveKeys.count(K)!=0 || StagedKeys.count(K)!=0; }
 Entry* Find(PageKey K) {
  auto I=Entries.find(K); return I==Entries.end()?nullptr:&I->second;
 }
 const Entry* Find(PageKey K) const {
  auto I=Entries.find(K); return I==Entries.end()?nullptr:&I->second;
 }
 Entry* Match(Ticket T,PageState State) {
  auto* E=Find(T.Key);
  return T && E && E->Operation==T.Id && E->State==State?E:nullptr;
 }
 void ReleasePending(const Entry& E) { InFlight-=E.Size; --PendingCount; }
 void Erase(PageKey K,const Entry& E) { Charged-=E.Size; Entries.erase(K); }
 Bytes MissingStagedBytes() const {
  Bytes Total=0;
  for (const auto& K:StagedKeys) {
   const auto* E=Find(K.first);
   // A retiring page cannot be reused until its old allocation is freed.
   if (!E || E->State==PageState::Retiring) {
    if (!Add(Total,K.second)) return std::numeric_limits<Bytes>::max();
   }
  }
  return Total;
 }
 void ResetStage() { StagedId=0; Staged.clear(); StagedKeys.clear(); }

public:
 explicit PageResidencyLedger(Limits L):Config(L) {}
 PageResidencyLedger(const PageResidencyLedger&)=delete;
 PageResidencyLedger& operator=(const PageResidencyLedger&)=delete;

 Bytes ChargedBytes() const { return Charged; }
 Bytes InFlightBytes() const { return InFlight; }
 std::size_t InFlightPages() const { return PendingCount; }
 std::size_t TrackedPages() const { return Entries.size(); }
 bool OverBudget() const { return Charged>Config.Budget; }
 void SetBudget(Bytes NewBudget) { Config.Budget=NewBudget; } // no implicit release
 PageState State(PageKey K) const {
  const auto* E=Find(K); return E?E->State:PageState::Absent;
 }
 bool IsPinned(PageKey K) const { return Pinned(K); }
 Snapshot ActiveSnapshot() const { return Active; }
 Serial PendingSnapshot() const { return StagedId; }

 // Stage an already-qualified exact-cover cut. No rendering/LOD qualification
 // is performed here. The old cut stays pinned until a complete atomic commit.
 // A fully resident lower cut may be committed after a budget reduction.
 Serial StageCut(const std::vector<PageDemand>& Requested) {
  if (Requested.empty() || Requested.size()>Config.MaxTrackedPages) return 0;
  std::map<PageKey,Bytes> Keys;
  Bytes Target=0, Union=0;
  std::size_t UnionCount=ActiveKeys.size();
  bool AllResident=true;
  const auto Revision=Requested.front().Key.Revision;
  for (const auto& P:Requested) {
   if (!Valid(P) || P.Key.Revision!=Revision || !Keys.emplace(P.Key,P.Size).second || !Add(Target,P.Size)) return 0;
   const auto* E=Find(P.Key);
   if (E && E->Size!=P.Size) return 0;
   AllResident=AllResident && E && E->State==PageState::Resident;
   if (!ActiveKeys.count(P.Key)) {
    if (UnionCount==Config.MaxTrackedPages || !Add(Union,P.Size)) return 0;
    ++UnionCount;
   }
  }
  for (const auto& A:ActiveKeys) if (!Add(Union,A.second)) return 0;
  if (Target>Config.Budget || (!AllResident && Union>Config.Budget)) return 0;
  const Serial Id=NextToken();
  if (!Id) return 0;
  Staged=Requested; StagedKeys=std::move(Keys); StagedId=Id;
  // A page requested by an exact-cover cut ceases to be speculative.
  for (const auto& K:StagedKeys) if (auto* E=Find(K.first)) E->Class=Priority::Demand;
  return Id;
 }
 bool CancelStage(Serial Id) {
  if (!Id || Id!=StagedId) return false;
  ResetStage(); return true;
 }
 std::vector<PageDemand> MissingPages(Serial Id) const {
  std::vector<PageDemand> Out;
  if (!Id || Id!=StagedId) return Out;
  for (const auto& P:Staged) if (State(P.Key)==PageState::Absent) Out.push_back(P);
  return Out;
 }
 bool CommitCut(Serial Id) {
  if (!Id || Id!=StagedId) return false;
  Bytes Size=0;
  for (const auto& P:Staged) {
   const auto* E=Find(P.Key);
   if (!E || E->State!=PageState::Resident || E->Size!=P.Size || !Add(Size,P.Size)) return false;
  }
  if (Size>Config.Budget) return false;
  Snapshot Next; Next.Id=Id; Next.Pages.reserve(Staged.size());
  for (const auto& P:Staged) {
   auto* E=Find(P.Key); Touch(*E);
   Next.Pages.push_back(P.Key);
  }
  Active=std::move(Next); ActiveKeys=std::move(StagedKeys);
  ResetStage(); return true;
 }
 void ClearCut() {
  // CPU pins removed only. Render snapshots may still hold RHI references;
  // caller must retire them with a last-use GPU fence before acknowledgement.
  Active=Snapshot{}; ActiveKeys.clear(); ResetStage();
 }

 Reservation Reserve(PageDemand P,Priority Class) {
  if (!Valid(P)) return {ReserveResult::Invalid,{}};
  const auto SI=StagedKeys.find(P.Key);
  const bool Required=SI!=StagedKeys.end();
  if (Required && SI->second!=P.Size) return {ReserveResult::SizeMismatch,{}};
  if (Required) Class=Priority::Demand;
  if (auto* E=Find(P.Key)) {
   if (E->Size!=P.Size) return {ReserveResult::SizeMismatch,{}};
   if (E->State==PageState::Retiring) return {ReserveResult::Retiring,{}};
   if (Class==Priority::Demand) E->Class=Class;
   if (E->State==PageState::Resident) { Touch(*E); return {ReserveResult::Resident,{}}; }
   return {ReserveResult::Pending,{}};
  }
  if (PendingCount>=Config.MaxInFlightPages || InFlight>Config.MaxInFlightBytes ||
      P.Size>Config.MaxInFlightBytes-InFlight) return {ReserveResult::InFlightLimit,{}};
  if (Entries.size()>=Config.MaxTrackedPages || Charged>Config.Budget ||
      P.Size>Config.Budget-Charged ||
      (!Required && MissingStagedBytes()>Config.Budget-Charged-P.Size))
   return {ReserveResult::NoCapacity,{}};
  const Serial Id=NextToken();
  if (!Id) return {ReserveResult::Invalid,{}};
  Entry E{P.Size,PageState::Reserved,Class,Id,0}; Touch(E);
  Entries.emplace(P.Key,E); Charged+=P.Size; InFlight+=P.Size; ++PendingCount;
  return {ReserveResult::Reserved,{P.Key,Id}};
 }
 // Reservation owns budget before the backend allocates. The caller must
 // never allocate more than Size or silently allocate outside this ledger.
 bool BeginUpload(Ticket T) {
  auto* E=Match(T,PageState::Reserved);
  if (!E) return false;
  E->State=PageState::Uploading; return true;
 }
 bool CancelReservation(Ticket T) {
  auto* E=Match(T,PageState::Reserved);
  if (!E) return false;
  ReleasePending(*E); Erase(T.Key,*E); return true;
 }
 // Only after the backend's upload GPU fence is signalled; render-command
 // completion alone is insufficient. A canceled staged upload can finish and
 // become an unpinned cache entry. Its bytes remain charged until retirement.
 bool AcknowledgeUpload(Ticket T) {
  auto* E=Match(T,PageState::Uploading);
  if (!E) return false;
  ReleasePending(*E); E->State=PageState::Resident; Touch(*E); return true;
 }
 // Failure acknowledgement also asserts all associated allocations are freed.
 bool AcknowledgeFailedUploadReleased(Ticket T) {
  auto* E=Match(T,PageState::Uploading);
  if (!E) return false;
  ReleasePending(*E); Erase(T.Key,*E); return true;
 }
 bool TouchResident(PageKey K) {
  auto* E=Find(K);
  if (!E || E->State!=PageState::Resident) return false;
  Touch(*E); return true;
 }

 // Speculation never requests eviction. Demand eviction prefers unused
 // speculative pages then LRU. These are candidates, not freed bytes.
 std::vector<PageKey> EvictionCandidates(Priority RequestClass) const {
  std::vector<PageKey> Out;
  if (RequestClass==Priority::Speculative) return Out;
  for (const auto& P:Entries)
   if (P.second.State==PageState::Resident && !Pinned(P.first)) Out.push_back(P.first);
  std::sort(Out.begin(),Out.end(),[&](PageKey A,PageKey B){
   const auto& X=*Find(A); const auto& Y=*Find(B);
   return std::tie(X.Class,X.LastUse,A)<std::tie(Y.Class,Y.LastUse,B);
  });
  return Out;
 }
 Ticket BeginRetire(PageKey K) {
  auto* E=Find(K);
  if (!E || E->State!=PageState::Resident || Pinned(K)) return {};
  const Serial Id=NextToken();
  if (!Id) return {};
  E->State=PageState::Retiring; E->Operation=Id;
  return {K,Id};
 }
 // Only after every snapshot referencing this resource is past its GPU
 // last-use fence AND the backend allocation is actually released.
 bool AcknowledgeRetired(Ticket T) {
  auto* E=Match(T,PageState::Retiring);
  if (!E) return false;
  Erase(T.Key,*E); return true;
 }
};
} // namespace SplatviewerStreaming
