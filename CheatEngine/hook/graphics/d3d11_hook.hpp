#include <windows.h>
#include <d3d11.h>
#include <d3dcompiler.h>
#include <mutex>
#include <vector>
#include <cmath>
#include <stdio.h>
#include "../core/shared_state.hpp"
#include "../input/input_hook.hpp"
#include "../engine/lua_engine.hpp"
#include "direct_x.hpp"


// Typedefs
typedef HRESULT(__stdcall* PresentPtr)(IDXGISwapChain* pSwapChain, UINT SyncInterval, UINT Flags);
typedef void(__stdcall* DrawIndexedPtr)(ID3D11DeviceContext* pContext, UINT IndexCount, UINT StartIndexLocation, INT BaseVertexLocation);

namespace D3D11Hook {
    // Pointers to original functions
    inline PresentPtr oPresent = nullptr;
    inline DrawIndexedPtr oDrawIndexed = nullptr;
    using DirectX::Log;
    using DirectX::Vertex;
    using DirectX::shaderCode;
    using DirectX::AddCircle;
    using DirectX::AddFilledCircle;
    using DirectX::AddChar;
    using DirectX::CreateConsole;
    using DirectX::HookVTable;
    using DirectX::UnhookVTable;
    using DirectX::BuildUIMesh;
    void InitFont();
    
    // D3D Objects
    inline ID3D11Device* pDevice = nullptr;
    inline ID3D11DeviceContext* pContext = nullptr;
    inline ID3D11DepthStencilState* pDepthDisabledState = nullptr;
    
    // Global VTable Pointers
    inline void** g_pSwapChainVTable = nullptr;
    inline void** g_pContextVTable = nullptr;

    // State
    inline bool initialized = false;

    // --- Rendering Resources ---
    inline ID3D11VertexShader* pVertexShader = nullptr;
    inline ID3D11PixelShader* pPixelShader = nullptr;
    inline ID3D11InputLayout* pInputLayout = nullptr;
    inline ID3D11Buffer* pVertexBuffer = nullptr;
    inline ID3D11BlendState* pBlendState = nullptr;
    inline ID3D11RasterizerState* pRasterizerState = nullptr;
    inline ID3D11ShaderResourceView* pFontSRV = nullptr;
    inline ID3D11SamplerState* pFontSampler = nullptr;




    // --- Debug Helper ---


    inline void InitFont() {
        if (pFontSRV) return;

        // 1. Create Font Atlas
        const int texSide = 512;
        std::vector<uint8_t> pixels(texSide * texSide, 0);
        DirectX::CreateFontAtlas(pixels, texSide, texSide);

        // 2. Create D3D11 Texture
        D3D11_TEXTURE2D_DESC desc = {};
        desc.Width = texSide;
        desc.Height = texSide;
        desc.MipLevels = 1;
        desc.ArraySize = 1;
        desc.Format = DXGI_FORMAT_R8_UNORM;
        desc.SampleDesc.Count = 1;
        desc.Usage = D3D11_USAGE_IMMUTABLE;
        desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;

        D3D11_SUBRESOURCE_DATA data = { pixels.data(), texSide, 0 };
        ID3D11Texture2D* pTexture = nullptr;
        if (SUCCEEDED(pDevice->CreateTexture2D(&desc, &data, &pTexture))) {
            pDevice->CreateShaderResourceView(pTexture, nullptr, &pFontSRV);
            pTexture->Release();
        }

        // 3. Create Sampler
        D3D11_SAMPLER_DESC sampDesc = {};
        sampDesc.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
        sampDesc.AddressU = D3D11_TEXTURE_ADDRESS_CLAMP;
        sampDesc.AddressV = D3D11_TEXTURE_ADDRESS_CLAMP;
        sampDesc.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
        sampDesc.ComparisonFunc = D3D11_COMPARISON_NEVER;
        sampDesc.MinLOD = 0;
        sampDesc.MaxLOD = D3D11_FLOAT32_MAX;
        pDevice->CreateSamplerState(&sampDesc, &pFontSampler);

        printf("[Pyngine] Font Atlas Initialized (Consolas)\n");
    }

    inline void InitPipeline() {
        if (pVertexShader) return;
        if (!pDevice) return;

        ID3DBlob* vsBlob = nullptr;
        ID3DBlob* psBlob = nullptr;
        ID3DBlob* errorBlob = nullptr;

        // Compile Vertex Shader
        HRESULT hr = D3DCompile(shaderCode, strlen(shaderCode), nullptr, nullptr, nullptr, "VS_Main", "vs_4_0", 0, 0, &vsBlob, &errorBlob);
        if (FAILED(hr)) {
            if (errorBlob) {
                printf("[Error] VS Compile: %s\n", (char*)errorBlob->GetBufferPointer());
                errorBlob->Release();
            }
            return;
        }

        pDevice->CreateVertexShader(vsBlob->GetBufferPointer(), vsBlob->GetBufferSize(), nullptr, &pVertexShader);
        
        // Input Layout
        D3D11_INPUT_ELEMENT_DESC layout[] = {
            { "POSITION", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 0, D3D11_INPUT_PER_VERTEX_DATA, 0 },
            { "TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT, 0, 16, D3D11_INPUT_PER_VERTEX_DATA, 0 },
            { "COLOR", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 24, D3D11_INPUT_PER_VERTEX_DATA, 0 },
        };
        pDevice->CreateInputLayout(layout, 3, vsBlob->GetBufferPointer(), vsBlob->GetBufferSize(), &pInputLayout);
        vsBlob->Release();

        // Compile Pixel Shader
        hr = D3DCompile(shaderCode, strlen(shaderCode), nullptr, nullptr, nullptr, "PS_Main", "ps_4_0", 0, 0, &psBlob, &errorBlob);
        if (FAILED(hr)) {
            if (errorBlob) {
                printf("[Error] PS Compile: %s\n", (char*)errorBlob->GetBufferPointer());
                errorBlob->Release();
            }
            return;
        }

        pDevice->CreatePixelShader(psBlob->GetBufferPointer(), psBlob->GetBufferSize(), nullptr, &pPixelShader);
        psBlob->Release();
        
        // Blend State
        D3D11_BLEND_DESC blendDesc;
        ZeroMemory(&blendDesc, sizeof(blendDesc));
        blendDesc.RenderTarget[0].BlendEnable = TRUE;
        blendDesc.RenderTarget[0].SrcBlend = D3D11_BLEND_SRC_ALPHA;
        blendDesc.RenderTarget[0].DestBlend = D3D11_BLEND_INV_SRC_ALPHA;
        blendDesc.RenderTarget[0].BlendOp = D3D11_BLEND_OP_ADD;
        blendDesc.RenderTarget[0].SrcBlendAlpha = D3D11_BLEND_ONE;
        blendDesc.RenderTarget[0].DestBlendAlpha = D3D11_BLEND_ZERO;
        blendDesc.RenderTarget[0].BlendOpAlpha = D3D11_BLEND_OP_ADD;
        blendDesc.RenderTarget[0].RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_ALL;
        pDevice->CreateBlendState(&blendDesc, &pBlendState);

        // Rasterizer
        D3D11_RASTERIZER_DESC rasterDesc;
        ZeroMemory(&rasterDesc, sizeof(rasterDesc));
        rasterDesc.FillMode = D3D11_FILL_SOLID;
        rasterDesc.CullMode = D3D11_CULL_NONE;
        pDevice->CreateRasterizerState(&rasterDesc, &pRasterizerState);

        // Vertex Buffer
        D3D11_BUFFER_DESC bd;
        ZeroMemory(&bd, sizeof(bd));
        bd.Usage = D3D11_USAGE_DYNAMIC;
        bd.ByteWidth = sizeof(Vertex) * 1024; 
        bd.BindFlags = D3D11_BIND_VERTEX_BUFFER;
        bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
        pDevice->CreateBuffer(&bd, nullptr, &pVertexBuffer);
        
        printf("[Pyngine] Pipeline Initialized\n");
        InitFont();
    }

    inline void RenderScene(IDXGISwapChain* pSwapChain) {
        if (!pContext || !pDevice) return;
        
        InitPipeline(); // Will check if already init
        if (!pVertexShader) return;
        
        // --- 1. Get BackBuffer RTV ---
        ID3D11Texture2D* backBuffer = nullptr;
        ID3D11RenderTargetView* rtv = nullptr;
        if (SUCCEEDED(pSwapChain->GetBuffer(0, __uuidof(ID3D11Texture2D), (void**)&backBuffer))) {
             pDevice->CreateRenderTargetView(backBuffer, nullptr, &rtv);
             backBuffer->Release();
        }
        if (!rtv) return;

        // --- 2. Setup Screen State ---
        // Backup
        ID3D11RenderTargetView* oldRTV = nullptr; ID3D11DepthStencilView* oldDSV = nullptr;
        pContext->OMGetRenderTargets(1, &oldRTV, &oldDSV);
        
        D3D11_VIEWPORT oldVP[D3D11_VIEWPORT_AND_SCISSORRECT_OBJECT_COUNT_PER_PIPELINE];
        UINT nVP = 1;
        pContext->RSGetViewports(&nVP, oldVP);

        // Set RTV & Viewport
        pContext->OMSetRenderTargets(1, &rtv, nullptr); // No Depth Buffer for drawing
        
        // Get width/height from RTV resource or just use 0,0 to max
        ID3D11Resource* res = nullptr;
        rtv->GetResource(&res);
        ID3D11Texture2D* tex = (ID3D11Texture2D*)res;
        D3D11_TEXTURE2D_DESC texDesc;
        tex->GetDesc(&texDesc);
        res->Release();
        
        D3D11_VIEWPORT vp;
        vp.Width = (float)texDesc.Width;
        vp.Height = (float)texDesc.Height;
        vp.MinDepth = 0.0f;
        vp.MaxDepth = 1.0f;
        vp.TopLeftX = 0;
        vp.TopLeftY = 0;
        pContext->RSSetViewports(1, &vp);

        // --- 3. Render Pipeline ---
        // Backup
        ID3D11Buffer* oldVB = nullptr; UINT oldStride = 0, oldOffset = 0;
        ID3D11InputLayout* oldLayout = nullptr;
        ID3D11VertexShader* oldVS = nullptr;
        ID3D11PixelShader* oldPS = nullptr;
        ID3D11RasterizerState* oldRS = nullptr;
        ID3D11BlendState* oldBlend = nullptr; float oldBlendFactor[4]; UINT oldSampleMask;
        ID3D11DepthStencilState* oldDepthState = nullptr; UINT oldDepthRef = 0;
        D3D11_PRIMITIVE_TOPOLOGY oldTopology = D3D11_PRIMITIVE_TOPOLOGY_UNDEFINED;
        
        pContext->IAGetVertexBuffers(0, 1, &oldVB, &oldStride, &oldOffset);
        pContext->IAGetInputLayout(&oldLayout);
        pContext->VSGetShader(&oldVS, nullptr, 0);
        pContext->PSGetShader(&oldPS, nullptr, 0);
        pContext->RSGetState(&oldRS);
        pContext->OMGetBlendState(&oldBlend, oldBlendFactor, &oldSampleMask);
        pContext->OMGetDepthStencilState(&oldDepthState, &oldDepthRef);
        pContext->IAGetPrimitiveTopology(&oldTopology);
        
        // Backup Shader Resources & Samplers (Slot 0)
        ID3D11ShaderResourceView* oldSRV = nullptr;
        ID3D11SamplerState* oldSampler = nullptr;
        pContext->PSGetShaderResources(0, 1, &oldSRV);
        pContext->PSGetSamplers(0, 1, &oldSampler);

        // Set State
        float blendFactor[] = { 0.f, 0.f, 0.f, 0.f };
        pContext->OMSetBlendState(pBlendState, blendFactor, 0xffffffff);
        pContext->RSSetState(pRasterizerState);
        pContext->OMSetDepthStencilState(pDepthDisabledState, 0); // Disable Depth Test!
        
        pContext->IASetInputLayout(pInputLayout);
        pContext->VSSetShader(pVertexShader, nullptr, 0);
        pContext->PSSetShader(pPixelShader, nullptr, 0);
        
        // Bind Font Resources
        pContext->PSSetShaderResources(0, 1, &pFontSRV);
        pContext->PSSetSamplers(0, 1, &pFontSampler);
        
        pContext->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_LINELIST);
        
        // Update Buffer
        D3D11_MAPPED_SUBRESOURCE mapped;
        if (SUCCEEDED(pContext->Map(pVertexBuffer, 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped))) {
            Vertex* v = (Vertex*)mapped.pData;
            int vc = 0; 
            float ratio = (float)texDesc.Width / (float)texDesc.Height; 

            // --- Pass 1: Filled Rectangles (Triangles) ---
            int triangle_start = 0;
            {
                std::lock_guard<std::mutex> lock(SharedState::g_uiMutex);
                for (const auto& el : SharedState::g_uiElements) {
                    if (el.type == UIElementType::FILLED_RECT) {
                        if (vc + 6 >= 1024) break;
                        float x1 = el.x1, y1 = el.y1, x2 = el.x2, y2 = el.y2;
                        v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                    }
                    else if (el.type == UIElementType::TEXT) {
                        if (vc + 128 >= 1024) break; // Multi-tri text in triangle pass
                        float tx = el.x1, ty = el.y1, tsize = el.x2;
                        for (char c : el.text) {
                            if (vc + 6 >= 1024) break;
                            vc += AddChar(v + vc, c, tx, ty, tsize, ratio, el.r, el.g, el.b, el.a);
                            tx += tsize * 0.5f;
                        }
                    }
                    else if (el.type == UIElementType::FILLED_CIRCLE) {
                        if (vc + 100 >= 1024) break;
                        vc += AddFilledCircle(v + vc, el.x1, el.y1, el.x2, ratio, el.r, el.g, el.b, el.a);
                    }
                }
                for (const auto& el : SharedState::g_luaElements) {
                     if (el.type == UIElementType::FILLED_RECT) {
                        if (vc + 6 >= 1024) break;
                        float x1 = el.x1, y1 = el.y1, x2 = el.x2, y2 = el.y2;
                        v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                    }
                    else if (el.type == UIElementType::TEXT) {
                        if (vc + 128 >= 1024) break; 
                        float tx = el.x1, ty = el.y1, tsize = el.x2;
                        for (char c : el.text) {
                            if (vc + 6 >= 1024) break;
                            vc += AddChar(v + vc, c, tx, ty, tsize, ratio, el.r, el.g, el.b, el.a);
                            tx += tsize * 0.5f;
                        }
                    }
                    else if (el.type == UIElementType::FILLED_CIRCLE) {
                        if (vc + 100 >= 1024) break;
                        vc += AddFilledCircle(v + vc, el.x1, el.y1, el.x2, ratio, el.r, el.g, el.b, el.a);
                    }
                }
                
                // Lua Elements (Filled) - Needs Normalization
                float invW = 2.0f / (float)texDesc.Width;
                float invH = 2.0f / (float)texDesc.Height;

                for (const auto& el : SharedState::g_luaElements) {
                     if (el.type == UIElementType::FILLED_RECT) {
                        if (vc + 6 >= 1024) break;
                        float x1 = el.x1 * invW - 1.0f;
                        float y1 = 1.0f - el.y1 * invH;
                        float x2 = el.x2 * invW - 1.0f;
                        float y2 = 1.0f - el.y2 * invH;
                        
                        v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                    }
                    else if (el.type == UIElementType::TEXT) {
                        if (vc + 128 >= 1024) break; 
                        float tx = el.x1 * invW - 1.0f;
                        float ty = 1.0f - el.y1 * invH;
                        float tsize = el.x2 * invH;

                        for (char c : el.text) {
                            if (vc + 6 >= 1024) break;
                            vc += AddChar(v + vc, c, tx, ty, tsize, ratio, el.r, el.g, el.b, el.a);
                            tx += tsize * 0.5f;
                        }
                    }
                    else if (el.type == UIElementType::FILLED_CIRCLE) {
                        if (vc + 100 >= 1024) break;
                        float cx = el.x1 * invW - 1.0f;
                        float cy = 1.0f - el.y1 * invH;
                        float rad = el.x2 * invH;
                        vc += AddFilledCircle(v + vc, cx, cy, rad, ratio, el.r, el.g, el.b, el.a);
                    }
                }
            }
            int triangle_count = vc - triangle_start;

            // --- Pass 2: Lines (Outlines + Text + Crosshair) ---
            int line_start = vc;

            {
                std::lock_guard<std::mutex> lock(SharedState::g_uiMutex);
                for (const auto& el : SharedState::g_uiElements) {
                    if (vc + 40 >= 1024) break; 

                    if (el.type == UIElementType::RECT) {
                        float x1 = el.x1, y1 = el.y1, x2 = el.x2, y2 = el.y2;
                        v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                    }
                    else if (el.type == UIElementType::CIRCLE) {
                        if (vc + 64 >= 1024) break;
                        vc += AddCircle(v + vc, el.x1, el.y1, el.x2, ratio, el.r, el.g, el.b, el.a);
                    }
                }
                for (const auto& el : SharedState::g_luaElements) {
                    if (vc + 40 >= 1024) break; 

                    if (el.type == UIElementType::RECT) {
                        float x1 = el.x1, y1 = el.y1, x2 = el.x2, y2 = el.y2;
                        v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                    }
                    else if (el.type == UIElementType::CIRCLE) {
                        if (vc + 64 >= 1024) break;
                        vc += AddCircle(v + vc, el.x1, el.y1, el.x2, ratio, el.r, el.g, el.b, el.a);
                    }
                }
                
                // Lua Elements (Outlines) - Needs Normalization
                float invW = 2.0f / (float)texDesc.Width;
                float invH = 2.0f / (float)texDesc.Height;

                for (const auto& el : SharedState::g_luaElements) {
                    if (vc + 40 >= 1024) break; 

                    if (el.type == UIElementType::RECT) {
                        float x1 = el.x1 * invW - 1.0f;
                        float y1 = 1.0f - el.y1 * invH;
                        float x2 = el.x2 * invW - 1.0f;
                        float y2 = 1.0f - el.y2 * invH;
                        
                        v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x2, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                        v[vc++] = { x1, y2, 0, 1, -1, -1, el.r, el.g, el.b, el.a }; v[vc++] = { x1, y1, 0, 1, -1, -1, el.r, el.g, el.b, el.a };
                    }
                    else if (el.type == UIElementType::CIRCLE) {
                        if (vc + 64 >= 1024) break;
                        float cx = el.x1 * invW - 1.0f;
                        float cy = 1.0f - el.y1 * invH;
                        float rad = el.x2 * invH;
                        vc += AddCircle(v + vc, cx, cy, rad, ratio, el.r, el.g, el.b, el.a);
                    }
                }
            }
            int line_count = vc - line_start;
            
            pContext->Unmap(pVertexBuffer, 0);
            
            UINT stride = sizeof(Vertex);
            UINT offset = 0;
            pContext->IASetVertexBuffers(0, 1, &pVertexBuffer, &stride, &offset);
            
            // Draw Triangles
            if (triangle_count > 0) {
                pContext->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
                pContext->Draw(triangle_count, triangle_start);
            }

            // Draw Lines
            if (line_count > 0) {
                pContext->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_LINELIST);
                pContext->Draw(line_count, line_start);
            }
        }

        // Restore State
        pContext->IASetVertexBuffers(0, 1, &oldVB, &oldStride, &oldOffset);
        pContext->IASetInputLayout(oldLayout);
        pContext->VSSetShader(oldVS, nullptr, 0);
        pContext->PSSetShader(oldPS, nullptr, 0);
        
        pContext->PSSetShaderResources(0, 1, &oldSRV);
        pContext->PSSetSamplers(0, 1, &oldSampler);
        if (oldSRV) oldSRV->Release();
        if (oldSampler) oldSampler->Release();
        
        pContext->RSSetState(oldRS);
        pContext->OMSetBlendState(oldBlend, oldBlendFactor, oldSampleMask);
        pContext->OMSetDepthStencilState(oldDepthState, oldDepthRef);
        pContext->IASetPrimitiveTopology(oldTopology);
        
        // Restore RTV/VP
        pContext->OMSetRenderTargets(1, &oldRTV, oldDSV);
        pContext->RSSetViewports(nVP, oldVP);

        if (oldVB) oldVB->Release();
        if (oldLayout) oldLayout->Release();
        if (oldVS) oldVS->Release();
        if (oldPS) oldPS->Release();
        if (oldRS) oldRS->Release();
        if (oldBlend) oldBlend->Release();
        if (oldDepthState) oldDepthState->Release();
        if (oldRTV) oldRTV->Release();
        if (oldDSV) oldDSV->Release();
        
        // Release our temporary RTV
        if (rtv) rtv->Release(); 
    }


    // --- Wallhack Helper ---
    inline void CreateDepthState(ID3D11Device* dev) {
        D3D11_DEPTH_STENCIL_DESC desc = {0};
        desc.DepthEnable = FALSE; // Disable Depth
        desc.DepthWriteMask = D3D11_DEPTH_WRITE_MASK_ALL;
        desc.DepthFunc = D3D11_COMPARISON_ALWAYS;
        desc.StencilEnable = FALSE;
        dev->CreateDepthStencilState(&desc, &pDepthDisabledState);
    }
    

    // --- Hook: Present ---
    inline HRESULT __stdcall hkPresent(IDXGISwapChain* pSwapChain, UINT SyncInterval, UINT Flags) {
        static int frame_count = 0;
        bool log_frame = (frame_count < 60); // Log first 60 frames
        frame_count++;

        if (log_frame) Log("[D3D11] Present Entry");

        if (!initialized) {
            Log("[Pyngine] hkPresent hit! Attempting Init...\n");
            
            if (SUCCEEDED(pSwapChain->GetDevice(__uuidof(ID3D11Device), (void**)&pDevice))) {
                Log("[Pyngine] Got D3D11 Device: %p\n", pDevice);
                pDevice->GetImmediateContext(&pContext);
                CreateDepthState(pDevice);
                
                // Initialize Input Hook
                DXGI_SWAP_CHAIN_DESC desc;
                pSwapChain->GetDesc(&desc);
                InputHook::Initialize(desc.OutputWindow);
                
                initialized = true;
            } else {
                static bool logged = false;
                if (!logged) {
                    Log("[Pyngine] Failed to get D3D11 Device! Game might be D3D12?\n");
                    logged = true;
                }
            }
        }
        
        if (initialized) {
            if (log_frame) Log("[D3D11] Render Start");
            // Clear Lua elements and run script
            SharedState::ClearLuaElements();
            LuaEngine::OnFrame();

            
            RenderScene(pSwapChain);
            if (log_frame) Log("[D3D11] Render End");
        }
        
        if (log_frame) Log("[D3D11] Calling Original");
        return oPresent(pSwapChain, SyncInterval, Flags);
    }
    

    
    // Dummy Window Proc
    
    // Dummy Window Proc
    inline LRESULT CALLBACK DXGIMsgProc(HWND hwnd, UINT uMsg, WPARAM wParam, LPARAM lParam) {
        return DefWindowProc(hwnd, uMsg, wParam, lParam);
    }

    inline bool Initialize() {
        CreateConsole();

        WNDCLASSEX wc = { 0 };
        wc.cbSize = sizeof(WNDCLASSEX);
        wc.style = CS_HREDRAW | CS_VREDRAW;
        wc.lpfnWndProc = DXGIMsgProc;
        wc.hInstance = GetModuleHandle(nullptr);
        wc.lpszClassName = "CheatEngineDummyClass";

        if (!RegisterClassEx(&wc)) {
            Log("[Pyngine] D3D11 RegisterClass failed\n");
            return false;
        }

        HWND hWnd = CreateWindow("CheatEngineDummyClass", "Dummy", WS_OVERLAPPEDWINDOW, 
                                 0, 0, 100, 100, nullptr, nullptr, wc.hInstance, nullptr);
        
        Log("[Pyngine] D3D11 Dummy Window Created: %p\n", hWnd);

        D3D_FEATURE_LEVEL featureLevel;
        const D3D_FEATURE_LEVEL featureLevels[] = { D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_1 };
        DXGI_SWAP_CHAIN_DESC scd = { 0 };
        scd.BufferCount = 1;
        scd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        scd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        scd.OutputWindow = hWnd;
        scd.SampleDesc.Count = 1;
        scd.Windowed = TRUE;
        scd.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;

        IDXGISwapChain* pDummySwapChain = nullptr;
        ID3D11Device* pDummyDevice = nullptr;
        ID3D11DeviceContext* pDummyContext = nullptr;

        Log("[Pyngine] Creating D3D11 DeviceAndSwapChain...\n");
        if (FAILED(D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, featureLevels, 2, 
                                                 D3D11_SDK_VERSION, &scd, &pDummySwapChain, &pDummyDevice, &featureLevel, &pDummyContext))) {
            Log("[Pyngine] D3D11CreateDeviceAndSwapChain Failed!\n");
            DestroyWindow(hWnd);
            UnregisterClass(wc.lpszClassName, wc.hInstance);
            return false;
        }
        Log("[Pyngine] D3D11 Device Created. Hooking VTables...\n");

        g_pSwapChainVTable = *reinterpret_cast<void***>(pDummySwapChain);
        g_pContextVTable = *reinterpret_cast<void***>(pDummyContext);

        // Hook Present (Index 8)
        HookVTable(g_pSwapChainVTable, 8, (void*)hkPresent, (void**)&oPresent);
        

        
        Log("[Pyngine] D3D11 Hooks Applied.\n");

        // Cleanup
        pDummySwapChain->Release();
        pDummyDevice->Release();
        pDummyContext->Release();
        DestroyWindow(hWnd);
        UnregisterClass(wc.lpszClassName, wc.hInstance);
        
        return true;
    }
    
    inline void Shutdown() {
        if (g_pSwapChainVTable && oPresent) {
            UnhookVTable(g_pSwapChainVTable, 8, (void*)oPresent);
        }
        if (g_pContextVTable && oDrawIndexed) {
            UnhookVTable(g_pContextVTable, 12, (void*)oDrawIndexed);
        }
        
        // Cleanup resources
        if (pVertexShader) pVertexShader->Release();
        if (pPixelShader) pPixelShader->Release();
        if (pInputLayout) pInputLayout->Release();
        if (pVertexBuffer) pVertexBuffer->Release();
        if (pBlendState) pBlendState->Release();
        if (pRasterizerState) pRasterizerState->Release();
        if (pDepthDisabledState) pDepthDisabledState->Release();
    }
}
