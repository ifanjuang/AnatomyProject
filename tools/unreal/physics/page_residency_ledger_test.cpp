#include "SplatPageResidencyLedger.h"
#include <cassert>
#include <iostream>
using namespace SplatviewerStreaming;

static PageDemand P(unsigned Page,Bytes Size=20,std::uint64_t Revision=1) { return {{Revision,Page},Size}; }
static Ticket Upload(PageResidencyLedger& L,PageDemand Page,Priority Class=Priority::Demand) {
 const auto R=L.Reserve(Page,Class);
 assert(R.Result==ReserveResult::Reserved && R.Token);
 assert(L.BeginUpload(R.Token));
 assert(L.AcknowledgeUpload(R.Token));
 return R.Token;
}
static void AtomicCut() {
 PageResidencyLedger L({100,40,80,2,16});
 const auto A=P(0),B=P(1),C=P(2);
 const auto S=L.StageCut({A,B});
 assert(S && L.ActiveSnapshot().Pages.empty());
 assert(L.MissingPages(S).size()==2);
 const auto R=L.Reserve(A,Priority::Demand);
 assert(R.Token && L.BeginUpload(R.Token));
 assert(!L.CommitCut(S));
 assert(!L.BeginRetire(A.Key));
 assert(L.AcknowledgeUpload(R.Token));
 assert(!L.CommitCut(S));
 Upload(L,B);
 assert(L.CommitCut(S));
 const auto Left=L.ActiveSnapshot(),Right=L.ActiveSnapshot();
 assert(Left.Id==S && Left.Pages==Right.Pages && Left.Pages.size()==2);
 const auto Next=L.StageCut({B,C});
 assert(Next && L.ActiveSnapshot().Id==S && L.IsPinned(A.Key) && L.IsPinned(C.Key));
 assert(!L.CommitCut(S));
 Upload(L,C);
 assert(L.CommitCut(Next));
 assert(!L.IsPinned(A.Key) && L.IsPinned(B.Key));
 const auto Retirement=L.BeginRetire(A.Key);
 assert(Retirement && L.ChargedBytes()==60);
 assert(!L.AcknowledgeUpload(R.Token));
 assert(L.State(A.Key)==PageState::Retiring);
 assert(L.AcknowledgeRetired(Retirement) && L.ChargedBytes()==40);
 assert(!L.AcknowledgeRetired(Retirement));
}
static void BudgetAndEviction() {
 PageResidencyLedger L({100,60,100,2,16});
 const auto A=P(0,40),B=P(1,30),C=P(2,30),D=P(3,10),E=P(4,40);
 Upload(L,A);
 const auto First=L.StageCut({A}); assert(L.CommitCut(First));
 Upload(L,B,Priority::Speculative);
 const auto Staged=L.StageCut({A,C}); assert(Staged);
 assert(L.Reserve(D,Priority::Speculative).Result==ReserveResult::NoCapacity);
 assert(L.EvictionCandidates(Priority::Speculative).empty());
 assert(L.EvictionCandidates(Priority::Demand)==std::vector<PageKey>{B.Key});
 const auto R=L.Reserve(C,Priority::Demand); assert(R.Token);
 assert(L.ChargedBytes()==100);
 assert(L.BeginUpload(R.Token) && !L.CommitCut(Staged));
 assert(!L.CancelReservation(R.Token));
 assert(L.AcknowledgeUpload(R.Token) && L.CommitCut(Staged));
 assert(!L.StageCut({A,C,E})); // impossible transient union/target
 assert(L.PendingSnapshot()==0);
 L.SetBudget(60);
 assert(L.OverBudget());
 assert(L.Reserve(D,Priority::Demand).Result==ReserveResult::NoCapacity);
 const auto Lower=L.StageCut({A}); assert(Lower && L.CommitCut(Lower));
 const auto T=L.BeginRetire(B.Key); assert(T && L.ChargedBytes()==100);
 assert(L.AcknowledgeRetired(T) && L.ChargedBytes()==70);
 const auto T2=L.BeginRetire(C.Key); assert(T2 && L.AcknowledgeRetired(T2));
 assert(!L.OverBudget() && L.ChargedBytes()==40);
}
static void GenerationsAndFailure() {
 PageResidencyLedger L({100,40,40,1,16});
 const auto A=P(0,20,1),B=P(0,20,2);
 const auto S=L.StageCut({A}); assert(S);
 auto R=L.Reserve(A,Priority::Demand); assert(R.Token);
 assert(L.Reserve(B,Priority::Demand).Result==ReserveResult::InFlightLimit);
 assert(L.BeginUpload(R.Token));
 const auto Next=L.StageCut({B}); assert(Next && Next!=S);
 assert(!L.CancelStage(S) && !L.CommitCut(S));
 assert(L.AcknowledgeUpload(R.Token));
 assert(L.State(A.Key)==PageState::Resident && L.State(B.Key)==PageState::Absent);
 assert(!L.CommitCut(Next));
 auto RB=L.Reserve(B,Priority::Demand); assert(RB.Token);
 assert(L.BeginUpload(RB.Token));
 assert(L.AcknowledgeFailedUploadReleased(RB.Token));
 assert(L.ChargedBytes()==20 && L.InFlightBytes()==0);
 auto Retry=L.Reserve(B,Priority::Demand);
 assert(Retry.Token && Retry.Token.Id!=RB.Token.Id);
 assert(!L.AcknowledgeUpload(RB.Token));
 assert(L.CancelReservation(Retry.Token));
 assert(L.Reserve({B.Key,21},Priority::Demand).Result==ReserveResult::SizeMismatch);
 assert(!L.StageCut({B,B}));
 assert(!L.StageCut({A,B})); // mixed revisions
 Upload(L,B);
 assert(L.CommitCut(Next));
 assert(L.ActiveSnapshot().Pages==std::vector<PageKey>{B.Key});
 L.ClearCut();
 assert(L.ActiveSnapshot().Pages.empty() && L.ChargedBytes()==40);
}
static void BoundsAndLru() {
 PageResidencyLedger L({60,20,40,2,3});
 const auto A=P(0),B=P(1),C=P(2),D=P(3);
 Upload(L,A); Upload(L,B,Priority::Speculative); Upload(L,C,Priority::Speculative);
 assert(L.TouchResident(B.Key));
 assert((L.EvictionCandidates(Priority::Demand)==std::vector<PageKey>{C.Key,B.Key,A.Key}));
 assert(L.Reserve(B,Priority::Demand).Result==ReserveResult::Resident);
 assert((L.EvictionCandidates(Priority::Demand)==std::vector<PageKey>{C.Key,A.Key,B.Key}));
 assert(L.Reserve(D,Priority::Demand).Result==ReserveResult::NoCapacity);
 assert(L.Reserve(P(9,21),Priority::Demand).Result==ReserveResult::Invalid);
 assert(L.Reserve(P(9,0),Priority::Demand).Result==ReserveResult::Invalid);
 assert(L.Reserve(P(9,1,0),Priority::Demand).Result==ReserveResult::Invalid);
}
int main() {
 AtomicCut(); BudgetAndEviction(); GenerationsAndFailure(); BoundsAndLru();
 std::cout<<"Page residency ledger: all four native CPU scenarios passed\n";
}
