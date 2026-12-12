// Optional offline adapter. Use only the pinned Qwen3 0.6B GGUF from the report.
// Write local float32 weights and a small manifest. Never distribute these files.
#include "llama.h"
#include "gguf.h"
#include <fstream>
#include <vector>
#include <iostream>
#include <string>
#include <cstring>

int main(int argc, char **argv) {
    if (argc != 3) {
        std::cerr << "usage: qwen_weights model.gguf weights.bin\n";
        return 1;
    }
    auto *gguf = gguf_init_from_file(argv[1],{true,nullptr});
    if (!gguf) return 2;
    std::ifstream input(argv[1],std::ios::binary);
    std::ofstream output(argv[2],std::ios::binary);
    if (!input || !output) return 3;
    for (int64_t i=0; i<gguf_get_n_tensors(gguf); ++i) {
        const auto *shape=gguf_get_tensor_ne(gguf,i);
        if (shape[2]!=1 || shape[3]!=1 || shape[0]<1 || shape[1]<1 ||
            shape[0]>8192 || shape[1]>160000) return 4;
        const auto type=gguf_get_tensor_type(gguf,i);
        const auto *traits=ggml_get_type_traits(type);
        if (!traits || shape[0]%traits->blck_size) return 5;
        const size_t bytes=shape[0]/traits->blck_size*traits->type_size;
        std::vector<char> packed(bytes);
        std::vector<float> row(shape[0]);
        input.seekg(gguf_get_data_offset(gguf)+gguf_get_tensor_offset(gguf,i));
        std::cout << gguf_get_tensor_name(gguf,i) << " " << shape[1] << " "
                  << shape[0] << " " << output.tellp() << "\n";
        for (int64_t n=0; n<shape[1]; ++n) {
            if (!input.read(packed.data(),bytes)) return 6;
            if (type==GGML_TYPE_F32) std::memcpy(row.data(),packed.data(),bytes);
            else if (traits->to_float) traits->to_float(packed.data(),row.data(),shape[0]);
            else return 7;
            if (!output.write(reinterpret_cast<const char*>(row.data()),shape[0]*sizeof(float))) return 8;
        }
    }
    gguf_free(gguf);
    return 0;
}
