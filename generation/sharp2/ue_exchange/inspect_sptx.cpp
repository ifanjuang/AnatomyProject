#include "SplatTextureExchange.h"
#include <fstream>
#include <iostream>
#include <string>
int main(int argc,char** argv){try{
 if(argc!=4)throw std::runtime_error("usage: inspect_sptx file actual-ply-sha256 actual-ply-rows");
 std::string hex=argv[2];if(hex.size()!=64||hex.find_first_not_of("0123456789abcdefABCDEF")!=std::string::npos)throw std::runtime_error("bad digest");
 std::array<uint8_t,32> sha{};for(size_t i=0;i<32;++i)sha[i]=uint8_t(std::stoul(hex.substr(i*2,2),nullptr,16));
 std::ifstream f(argv[1],std::ios::binary|std::ios::ate);if(!f)throw std::runtime_error("open failed");auto bytes=f.tellg();f.seekg(0);
 auto a=Sharp2Exchange::load(f,uint64_t(bytes),sha,std::stoul(argv[3]));
 // Exercise a nontrivial permutation and reject repeated source rows.
 std::vector<uint32_t> perm(a.rows);for(uint32_t i=0;i<a.rows;++i)perm[i]=a.rows-1-i;
 auto packed=Sharp2Exchange::packedRows(a,perm);for(uint32_t i=0;i<a.rows;++i)if(std::memcmp(packed.data()+16*i,a.primitives.data()+16*perm[i],64)!=0)throw std::runtime_error("permutation regression");
 if(a.rows>1){perm[1]=perm[0];bool rejected=false;try{Sharp2Exchange::packedRows(a,perm);}catch(const std::runtime_error&){rejected=true;}if(!rejected)throw std::runtime_error("duplicate row accepted");}
 std::cout<<a.rows<<" "<<a.photoW<<" "<<a.photoH<<" "<<a.flags<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
