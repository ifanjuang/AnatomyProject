#pragma once
// SPTEX001 CPU reference parser. Independent of UE and GPU resource ownership.
// Caller MUST hash the actual PLY and texture.sptx and compare the manifest.
// ExpectedPlySha is the actual 32-byte PLY SHA-256, not a string from metadata.
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <istream>
#include <stdexcept>
#include <vector>
namespace Sharp2Exchange {
struct Asset {
    uint32_t rows=0, photoH=0, photoW=0, gridH=0, gridW=0, flags=0;
    std::array<double,9> photoK{}, gridK{};
    std::vector<float> primitives, depth, normals;
    std::vector<uint8_t> rgba;
};
inline void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
inline void read(std::istream& s,void* p,size_t n){require(bool(s.read(static_cast<char*>(p),static_cast<std::streamsize>(n))),"truncated exchange");}
inline uint32_t u32(std::istream& s){std::array<uint8_t,4>b{};read(s,b.data(),4);return uint32_t(b[0])|(uint32_t(b[1])<<8)|(uint32_t(b[2])<<16)|(uint32_t(b[3])<<24);}
inline double f64(std::istream& s){uint64_t u=u32(s);u|=uint64_t(u32(s))<<32;double d;std::memcpy(&d,&u,8);return d;}
inline void floats(std::istream& s,std::vector<float>& v,size_t n){v.resize(n);const uint32_t one=1;const bool little=*reinterpret_cast<const uint8_t*>(&one)==1;
    if(little)read(s,v.data(),n*sizeof(float));else for(float& f:v){uint32_t u=u32(s);std::memcpy(&f,&u,4);}
    for(float f:v)require(std::isfinite(f),"nonfinite float");}
inline void camera(const std::array<double,9>& k){for(double v:k)require(std::isfinite(v),"nonfinite camera");require(k[0]>0&&k[4]>0&&k[3]==0&&k[6]==0&&k[7]==0&&k[8]==1,"invalid camera");}
inline Asset load(std::istream& s,uint64_t fileBytes,const std::array<uint8_t,32>& expectedPlySha,uint32_t expectedRows){
    static_assert(sizeof(float)==4&&sizeof(double)==8,"IEEE float size required");
    require(fileBytes>=216&&fileBytes<=512ull*1024*1024,"byte budget");
    char magic[8];read(s,magic,8);require(std::memcmp(magic,"SPTEX001",8)==0,"bad magic");
    require(u32(s)==1&&u32(s)==216,"unsupported version/header");
    Asset a;a.rows=u32(s);a.photoH=u32(s);a.photoW=u32(s);a.gridH=u32(s);a.gridW=u32(s);a.flags=u32(s);
    require(a.rows>0&&a.rows<=2000000&&a.rows==expectedRows&&a.flags<=1,"row count or flags");
    for(auto d:{a.photoH,a.photoW,a.gridH,a.gridW})require(d>0&&d<=16384,"dimension limit");
    uint64_t np=uint64_t(a.photoH)*a.photoW,ng=uint64_t(a.gridH)*a.gridW;
    require(np<=32000000&&ng<=32000000,"pixel budget");
    require(fileBytes==216+uint64_t(a.rows)*64+4*np+4*ng+(a.flags?12*ng:0),"length mismatch");
    std::array<uint8_t,32> sha{};read(s,sha.data(),32);require(sha==expectedPlySha,"PLY identity mismatch");
    for(double& f:a.photoK)f=f64(s);for(double& f:a.gridK)f=f64(s);camera(a.photoK);camera(a.gridK);
    floats(s,a.primitives,size_t(a.rows)*16);
    for(size_t i=0;i<a.primitives.size();i+=16){auto p=&a.primitives[i];require(p[2]>0&&p[15]>=0,"invalid primitive");}
    a.rgba.resize(size_t(np)*4);read(s,a.rgba.data(),a.rgba.size());
    for(size_t i=0;i<a.rgba.size();i+=4){auto p=&a.rgba[i];require(p[3]==255||(p[3]==0&&p[0]==0&&p[1]==0&&p[2]==0),"background RGB or invalid alpha");}
    floats(s,a.depth,ng);for(float z:a.depth)require(z>=0,"negative depth");
    if(a.flags){floats(s,a.normals,ng*3);for(size_t i=0;i<ng;++i){auto p=&a.normals[i*3];double l=double(p[0])*p[0]+double(p[1])*p[1]+double(p[2])*p[2];require(l<1e-10||(a.depth[i]>0&&std::abs(l-1)<.001),"invalid normal");}}
    require(s.peek()==std::char_traits<char>::eof(),"trailing data");return a;
}
// Use only the actual permutation returned by the renderer's quantizer.
// This V1 asset is a single subject-only PLY; no full-scene mixed mapping yet.
inline std::vector<float> packedRows(const Asset& a,const std::vector<uint32_t>& packedToSource){
    require(packedToSource.size()==a.rows&&a.primitives.size()==size_t(a.rows)*16,"permutation row count");
    std::vector<uint8_t> seen(a.rows,0);std::vector<float> out(a.primitives.size());
    for(size_t i=0;i<packedToSource.size();++i){uint32_t j=packedToSource[i];require(j<a.rows&&!seen[j],"non-bijective permutation");seen[j]=1;std::memcpy(out.data()+16*i,a.primitives.data()+16*size_t(j),16*sizeof(float));}
    return out;
}
}
