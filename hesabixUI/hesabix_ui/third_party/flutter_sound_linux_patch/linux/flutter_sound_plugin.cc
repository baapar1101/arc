#include "flutter_sound/flutter_sound_plugin.h"

#include <dlfcn.h>
#include <glib.h>
#include <gtk/gtk.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

namespace {

constexpr int kCodecDefault = 0;
constexpr int kCodecAacAdts = 1;
constexpr int kCodecMp3 = 4;
constexpr int kCodecPcm16 = 6;
constexpr int kCodecPcm16Wav = 7;

constexpr int kStateStopped = 0;
constexpr int kStatePlaying = 1;
constexpr int kStatePaused = 2;

enum PaSampleFormat { kPaSampleS16Le = 3 };
enum PaStreamDirection { kPaStreamPlayback = 1, kPaStreamRecord = 2 };

struct PaSampleSpec {
  int format;
  uint32_t rate;
  uint8_t channels;
};

using PaSimpleNew = void* (*)(const char*, const char*, int, const char*,
                              const char*, const PaSampleSpec*, const void*,
                              const void*, int*);
using PaSimpleFree = void (*)(void*);
using PaSimpleWrite = int (*)(void*, const void*, size_t, int*);
using PaSimpleRead = int (*)(void*, void*, size_t, int*);
using PaSimpleDrain = int (*)(void*, int*);
using PaSimpleFlush = int (*)(void*, int*);

struct PulseApi {
  void* handle = nullptr;
  PaSimpleNew simple_new = nullptr;
  PaSimpleFree simple_free = nullptr;
  PaSimpleWrite simple_write = nullptr;
  PaSimpleRead simple_read = nullptr;
  PaSimpleDrain simple_drain = nullptr;
  PaSimpleFlush simple_flush = nullptr;
  bool ok = false;
};

PulseApi& Pulse() {
  static PulseApi api;
  static std::once_flag once;
  std::call_once(once, []() {
    api.handle = dlopen("libpulse-simple.so.0", RTLD_NOW);
    if (api.handle == nullptr) {
      return;
    }
    api.simple_new = reinterpret_cast<PaSimpleNew>(dlsym(api.handle, "pa_simple_new"));
    api.simple_free =
        reinterpret_cast<PaSimpleFree>(dlsym(api.handle, "pa_simple_free"));
    api.simple_write =
        reinterpret_cast<PaSimpleWrite>(dlsym(api.handle, "pa_simple_write"));
    api.simple_read =
        reinterpret_cast<PaSimpleRead>(dlsym(api.handle, "pa_simple_read"));
    api.simple_drain =
        reinterpret_cast<PaSimpleDrain>(dlsym(api.handle, "pa_simple_drain"));
    api.simple_flush =
        reinterpret_cast<PaSimpleFlush>(dlsym(api.handle, "pa_simple_flush"));
    api.ok = api.simple_new && api.simple_free && api.simple_write &&
             api.simple_read && api.simple_drain && api.simple_flush;
  });
  return api;
}

// FFmpeg 8 / libavcodec 62 public layouts. Other majors stay unused so a
// mismatched ABI cannot corrupt decode/encode.
struct AvChannelLayout {
  int order;
  int nb_channels;
  uint64_t mask;
  void* opaque;
};

template <typename T>
T& AvField(void* base, size_t offset) {
  return *reinterpret_cast<T*>(static_cast<uint8_t*>(base) + offset);
}

struct AvApi {
  void* avcodec = nullptr;
  void* avformat = nullptr;
  void* avutil = nullptr;
  void* swr = nullptr;
  unsigned (*codec_version)() = nullptr;
  void* (*find_decoder)(int) = nullptr;
  void* (*find_encoder)(int) = nullptr;
  void* (*find_encoder_by_name)(const char*) = nullptr;
  void* (*alloc_context3)(const void*) = nullptr;
  void (*free_context)(void**) = nullptr;
  int (*parameters_to_context)(void*, const void*) = nullptr;
  int (*open2)(void*, const void*, void**) = nullptr;
  int (*send_packet)(void*, const void*) = nullptr;
  int (*receive_frame)(void*, void*) = nullptr;
  int (*send_frame)(void*, const void*) = nullptr;
  int (*receive_packet)(void*, void*) = nullptr;
  int (*open_input)(void**, const char*, void*, void**) = nullptr;
  int (*find_stream_info)(void*, void**) = nullptr;
  int (*find_best_stream)(void*, int, int, int, void**, int) = nullptr;
  int (*read_frame)(void*, void*) = nullptr;
  void (*close_input)(void**) = nullptr;
  void* (*frame_alloc)() = nullptr;
  void (*frame_free)(void**) = nullptr;
  void (*frame_unref)(void*) = nullptr;
  int (*frame_get_buffer)(void*, int) = nullptr;
  void* (*packet_alloc)() = nullptr;
  void (*packet_free)(void**) = nullptr;
  void (*packet_unref)(void*) = nullptr;
  void (*channel_layout_default)(void*, int) = nullptr;
  void* (*swr_alloc)() = nullptr;
  int (*swr_alloc_set_opts2)(void**, const void*, int, int, const void*, int, int,
                             int, void*) = nullptr;
  int (*swr_init)(void*) = nullptr;
  int (*swr_convert)(void*, uint8_t**, int, const uint8_t**, int) = nullptr;
  void (*swr_free)(void**) = nullptr;
  bool ok = false;
};

AvApi& Av() {
  static AvApi api;
  static std::once_flag once;
  std::call_once(once, []() {
    api.avcodec = dlopen("libavcodec.so.62", RTLD_NOW);
    api.avformat = dlopen("libavformat.so.62", RTLD_NOW);
    api.avutil = dlopen("libavutil.so.60", RTLD_NOW);
    api.swr = dlopen("libswresample.so.6", RTLD_NOW);
    if (!api.avcodec || !api.avformat || !api.avutil || !api.swr) {
      return;
    }
    auto load = [](void* handle, const char* name) {
      return dlsym(handle, name);
    };
    api.codec_version =
        reinterpret_cast<unsigned (*)()>(load(api.avcodec, "avcodec_version"));
    api.find_decoder = reinterpret_cast<void* (*)(int)>(
        load(api.avcodec, "avcodec_find_decoder"));
    api.find_encoder = reinterpret_cast<void* (*)(int)>(
        load(api.avcodec, "avcodec_find_encoder"));
    api.find_encoder_by_name = reinterpret_cast<void* (*)(const char*)>(
        load(api.avcodec, "avcodec_find_encoder_by_name"));
    api.alloc_context3 = reinterpret_cast<void* (*)(const void*)>(
        load(api.avcodec, "avcodec_alloc_context3"));
    api.free_context = reinterpret_cast<void (*)(void**)>(
        load(api.avcodec, "avcodec_free_context"));
    api.parameters_to_context = reinterpret_cast<int (*)(void*, const void*)>(
        load(api.avcodec, "avcodec_parameters_to_context"));
    api.open2 = reinterpret_cast<int (*)(void*, const void*, void**)>(
        load(api.avcodec, "avcodec_open2"));
    api.send_packet = reinterpret_cast<int (*)(void*, const void*)>(
        load(api.avcodec, "avcodec_send_packet"));
    api.receive_frame = reinterpret_cast<int (*)(void*, void*)>(
        load(api.avcodec, "avcodec_receive_frame"));
    api.send_frame = reinterpret_cast<int (*)(void*, const void*)>(
        load(api.avcodec, "avcodec_send_frame"));
    api.receive_packet = reinterpret_cast<int (*)(void*, void*)>(
        load(api.avcodec, "avcodec_receive_packet"));
    api.open_input = reinterpret_cast<int (*)(void**, const char*, void*, void**)>(
        load(api.avformat, "avformat_open_input"));
    api.find_stream_info = reinterpret_cast<int (*)(void*, void**)>(
        load(api.avformat, "avformat_find_stream_info"));
    api.find_best_stream =
        reinterpret_cast<int (*)(void*, int, int, int, void**, int)>(
            load(api.avformat, "av_find_best_stream"));
    api.read_frame =
        reinterpret_cast<int (*)(void*, void*)>(load(api.avformat, "av_read_frame"));
    api.close_input = reinterpret_cast<void (*)(void**)>(
        load(api.avformat, "avformat_close_input"));
    api.frame_alloc =
        reinterpret_cast<void* (*)()>(load(api.avutil, "av_frame_alloc"));
    api.frame_free =
        reinterpret_cast<void (*)(void**)>(load(api.avutil, "av_frame_free"));
    api.frame_unref =
        reinterpret_cast<void (*)(void*)>(load(api.avutil, "av_frame_unref"));
    api.frame_get_buffer = reinterpret_cast<int (*)(void*, int)>(
        load(api.avutil, "av_frame_get_buffer"));
    api.packet_alloc =
        reinterpret_cast<void* (*)()>(load(api.avcodec, "av_packet_alloc"));
    api.packet_free =
        reinterpret_cast<void (*)(void**)>(load(api.avcodec, "av_packet_free"));
    api.packet_unref =
        reinterpret_cast<void (*)(void*)>(load(api.avcodec, "av_packet_unref"));
    api.channel_layout_default = reinterpret_cast<void (*)(void*, int)>(
        load(api.avutil, "av_channel_layout_default"));
    api.swr_alloc = reinterpret_cast<void* (*)()>(load(api.swr, "swr_alloc"));
    api.swr_alloc_set_opts2 =
        reinterpret_cast<int (*)(void**, const void*, int, int, const void*, int,
                                 int, int, void*)>(
            load(api.swr, "swr_alloc_set_opts2"));
    api.swr_init = reinterpret_cast<int (*)(void*)>(load(api.swr, "swr_init"));
    api.swr_convert =
        reinterpret_cast<int (*)(void*, uint8_t**, int, const uint8_t**, int)>(
            load(api.swr, "swr_convert"));
    api.swr_free = reinterpret_cast<void (*)(void**)>(load(api.swr, "swr_free"));
    const unsigned version = api.codec_version ? api.codec_version() : 0;
    api.ok = (version >> 16) == 62 && api.find_decoder && api.find_encoder &&
             api.alloc_context3 && api.free_context && api.parameters_to_context &&
             api.open2 && api.send_packet && api.receive_frame && api.send_frame &&
             api.receive_packet && api.open_input && api.find_stream_info &&
             api.find_best_stream && api.read_frame && api.close_input &&
             api.frame_alloc && api.frame_free && api.frame_unref &&
             api.frame_get_buffer && api.packet_alloc && api.packet_free &&
             api.packet_unref && api.channel_layout_default &&
             api.swr_alloc_set_opts2 && api.swr_init && api.swr_convert &&
             api.swr_free;
  });
  return api;
}

bool AvHasAacEncoder() {
  AvApi& api = Av();
  if (!api.ok) {
    return false;
  }
  return api.find_encoder(86018) != nullptr ||
         (api.find_encoder_by_name && api.find_encoder_by_name("aac") != nullptr);
}

int SampleRateIndex(int sample_rate) {
  static const int kRates[] = {96000, 88200, 64000, 48000, 44100, 32000,
                               24000, 22050, 16000, 12000, 11025, 8000, 7350};
  for (int i = 0; i < 13; ++i) {
    if (kRates[i] == sample_rate) {
      return i;
    }
  }
  return 4;
}

void WriteAdtsHeader(uint8_t* hdr, int sample_rate, int channels, int payload) {
  const int freq = SampleRateIndex(sample_rate);
  const int chan = channels > 0 ? channels : 1;
  const int full = payload + 7;
  hdr[0] = 0xFF;
  hdr[1] = 0xF1;
  hdr[2] = static_cast<uint8_t>((1 << 6) | (freq << 2) | (chan >> 2));
  hdr[3] = static_cast<uint8_t>(((chan & 3) << 6) | (full >> 11));
  hdr[4] = static_cast<uint8_t>((full >> 3) & 0xFF);
  hdr[5] = static_cast<uint8_t>(((full & 7) << 5) | 0x1F);
  hdr[6] = 0xFC;
}

bool AvDecodeToPcm(const std::string& input, std::vector<uint8_t>* pcm,
                   int* out_rate, int* out_channels) {
  AvApi& api = Av();
  if (!api.ok) {
    return false;
  }
  void* format = nullptr;
  if (api.open_input(&format, input.c_str(), nullptr, nullptr) < 0) {
    return false;
  }
  bool ok = false;
  void* decoder_ctx = nullptr;
  void* frame = nullptr;
  void* packet = nullptr;
  void* swr = nullptr;
  do {
    if (api.find_stream_info(format, nullptr) < 0) {
      break;
    }
    const int stream_index =
        api.find_best_stream(format, 1, -1, -1, nullptr, 0);
    if (stream_index < 0) {
      break;
    }
    void** streams = AvField<void**>(format, 48);
    void* stream = streams[stream_index];
    void* codecpar = AvField<void*>(stream, 16);
    const int codec_id = AvField<int>(codecpar, 4);
    void* decoder = api.find_decoder(codec_id);
    if (decoder == nullptr) {
      break;
    }
    decoder_ctx = api.alloc_context3(decoder);
    if (decoder_ctx == nullptr ||
        api.parameters_to_context(decoder_ctx, codecpar) < 0 ||
        api.open2(decoder_ctx, decoder, nullptr) < 0) {
      break;
    }
    frame = api.frame_alloc();
    packet = api.packet_alloc();
    if (frame == nullptr || packet == nullptr) {
      break;
    }
    int rate = AvField<int>(decoder_ctx, 344);
    AvChannelLayout* in_layout =
        &AvField<AvChannelLayout>(decoder_ctx, 352);
    int channels = in_layout->nb_channels > 0 ? in_layout->nb_channels : 1;
    if (rate <= 0) {
      rate = 44100;
    }
    AvChannelLayout out_layout{};
    pcm->clear();
    bool got_audio = false;
    auto convert_frame = [&](void* decoded) {
      const int nb = AvField<int>(decoded, 112);
      const int fmt = AvField<int>(decoded, 116);
      const int frame_rate = AvField<int>(decoded, 180);
      AvChannelLayout* frame_layout = &AvField<AvChannelLayout>(decoded, 384);
      uint8_t** data = AvField<uint8_t**>(decoded, 96);
      if (nb <= 0 || data == nullptr) {
        return;
      }
      if (swr == nullptr) {
        const int use_rate = frame_rate > 0 ? frame_rate : rate;
        if (frame_layout->nb_channels > 0) {
          channels = frame_layout->nb_channels;
        }
        api.channel_layout_default(&out_layout, channels);
        if (api.swr_alloc_set_opts2(&swr, &out_layout, 1, use_rate, frame_layout,
                                    fmt, use_rate, 0, nullptr) < 0 ||
            api.swr_init(swr) < 0) {
          return;
        }
        rate = use_rate;
      }
      std::vector<uint8_t> out(static_cast<size_t>(nb * channels * 2 + 4096));
      uint8_t* out_ptr = out.data();
      const int converted =
          api.swr_convert(swr, &out_ptr, nb + 32,
                          const_cast<const uint8_t**>(data), nb);
      if (converted > 0) {
        pcm->insert(pcm->end(), out.begin(),
                    out.begin() + converted * channels * 2);
        got_audio = true;
      }
    };
    while (api.read_frame(format, packet) >= 0) {
      if (AvField<int>(packet, 36) == stream_index &&
          api.send_packet(decoder_ctx, packet) >= 0) {
        while (api.receive_frame(decoder_ctx, frame) >= 0) {
          convert_frame(frame);
          api.frame_unref(frame);
        }
      }
      api.packet_unref(packet);
    }
    api.send_packet(decoder_ctx, nullptr);
    while (api.receive_frame(decoder_ctx, frame) >= 0) {
      convert_frame(frame);
      api.frame_unref(frame);
    }
    if (got_audio) {
      *out_rate = rate;
      *out_channels = channels;
      ok = true;
    }
  } while (false);
  if (swr != nullptr) {
    api.swr_free(&swr);
  }
  if (packet != nullptr) {
    api.packet_free(&packet);
  }
  if (frame != nullptr) {
    api.frame_free(&frame);
  }
  if (decoder_ctx != nullptr) {
    api.free_context(&decoder_ctx);
  }
  api.close_input(&format);
  return ok;
}

bool AvEncodeAacFile(const std::string& path, const std::vector<uint8_t>& pcm,
                     int sample_rate, int channels, int bit_rate) {
  AvApi& api = Av();
  if (!api.ok || pcm.empty()) {
    return false;
  }
  void* encoder = api.find_encoder_by_name ? api.find_encoder_by_name("aac")
                                           : nullptr;
  if (encoder == nullptr) {
    encoder = api.find_encoder(86018);
  }
  if (encoder == nullptr) {
    return false;
  }
  void* ctx = api.alloc_context3(encoder);
  void* frame = api.frame_alloc();
  void* packet = api.packet_alloc();
  void* swr = nullptr;
  bool ok = false;
  do {
    if (ctx == nullptr || frame == nullptr || packet == nullptr) {
      break;
    }
    AvField<int>(ctx, 344) = sample_rate;
    AvField<int>(ctx, 348) = 8;  // AV_SAMPLE_FMT_FLTP
    AvField<int64_t>(ctx, 56) = bit_rate > 0 ? bit_rate : 128000;
    api.channel_layout_default(&AvField<AvChannelLayout>(ctx, 352), channels);
    if (api.open2(ctx, encoder, nullptr) < 0) {
      break;
    }
    int frame_size = AvField<int>(ctx, 376);
    if (frame_size <= 0) {
      frame_size = 1024;
    }
    AvChannelLayout in_layout{};
    AvChannelLayout out_layout{};
    api.channel_layout_default(&in_layout, channels);
    api.channel_layout_default(&out_layout, channels);
    if (api.swr_alloc_set_opts2(&swr, &out_layout, 8, sample_rate, &in_layout, 1,
                                sample_rate, 0, nullptr) < 0 ||
        api.swr_init(swr) < 0) {
      break;
    }
    std::ofstream out(path, std::ios::binary);
    if (!out) {
      break;
    }
    const int samples_total =
        static_cast<int>(pcm.size() / static_cast<size_t>(channels * 2));
    int offset = 0;
    auto flush_packets = [&]() {
      while (api.receive_packet(ctx, packet) >= 0) {
        uint8_t* data = AvField<uint8_t*>(packet, 24);
        const int size = AvField<int>(packet, 32);
        if (data != nullptr && size > 0) {
          const bool has_adts = size >= 2 && data[0] == 0xFF &&
                                (data[1] & 0xF0) == 0xF0;
          if (!has_adts) {
            uint8_t hdr[7];
            WriteAdtsHeader(hdr, sample_rate, channels, size);
            out.write(reinterpret_cast<const char*>(hdr), 7);
          }
          out.write(reinterpret_cast<const char*>(data), size);
        }
        api.packet_unref(packet);
      }
    };
    while (offset < samples_total) {
      const int chunk = std::min(frame_size, samples_total - offset);
      api.frame_unref(frame);
      AvField<int>(frame, 116) = 8;
      AvField<int>(frame, 112) = chunk;
      AvField<int>(frame, 180) = sample_rate;
      api.channel_layout_default(&AvField<AvChannelLayout>(frame, 384), channels);
      if (api.frame_get_buffer(frame, 0) < 0) {
        break;
      }
      const uint8_t* in_ptr =
          pcm.data() + static_cast<size_t>(offset * channels * 2);
      uint8_t** planar = AvField<uint8_t**>(frame, 96);
      api.swr_convert(swr, planar, chunk, &in_ptr, chunk);
      if (api.send_frame(ctx, frame) >= 0) {
        flush_packets();
      }
      offset += chunk;
    }
    api.send_frame(ctx, nullptr);
    flush_packets();
    ok = static_cast<bool>(out) && offset >= samples_total;
  } while (false);
  if (swr != nullptr) {
    api.swr_free(&swr);
  }
  if (packet != nullptr) {
    api.packet_free(&packet);
  }
  if (frame != nullptr) {
    api.frame_free(&frame);
  }
  if (ctx != nullptr) {
    api.free_context(&ctx);
  }
  return ok;
}

std::string TempPath(const char* suffix) {
  gchar* name = g_strdup_printf("hesabix-sound-XXXXXX%s", suffix);
  int fd = g_mkstemp(name);
  if (fd >= 0) {
    close(fd);
  }
  std::string path = name;
  g_free(name);
  return path;
}

bool WriteFile(const std::string& path, const uint8_t* data, size_t len) {
  std::ofstream out(path, std::ios::binary);
  if (!out) {
    return false;
  }
  out.write(reinterpret_cast<const char*>(data), static_cast<std::streamsize>(len));
  return static_cast<bool>(out);
}

bool ReadFile(const std::string& path, std::vector<uint8_t>* out) {
  std::ifstream in(path, std::ios::binary);
  if (!in) {
    return false;
  }
  in.seekg(0, std::ios::end);
  const auto size = in.tellg();
  if (size < 0) {
    return false;
  }
  in.seekg(0, std::ios::beg);
  out->resize(static_cast<size_t>(size));
  if (!out->empty()) {
    in.read(reinterpret_cast<char*>(out->data()), size);
  }
  return static_cast<bool>(in) || in.eof();
}

bool CommandExists(const char* name) {
  gchar* path = g_find_program_in_path(name);
  const bool ok = path != nullptr;
  g_free(path);
  return ok;
}

bool GstHasElement(const char* element) {
  if (!CommandExists("gst-inspect-1.0")) {
    return false;
  }
  gchar* cmd = g_strdup_printf("gst-inspect-1.0 %s >/dev/null 2>&1", element);
  const int rc = system(cmd);
  g_free(cmd);
  return rc == 0;
}

std::string FileUri(const std::string& path) {
  if (path.rfind("http://", 0) == 0 || path.rfind("https://", 0) == 0 ||
      path.rfind("file://", 0) == 0) {
    return path;
  }
  gchar* uri = g_filename_to_uri(path.c_str(), nullptr, nullptr);
  if (uri == nullptr) {
    return path;
  }
  std::string out = uri;
  g_free(uri);
  return out;
}

bool DecodeWithGst(const std::string& input_uri, int sample_rate, int channels,
                   std::vector<uint8_t>* pcm, int* out_rate, int* out_channels) {
  if (!CommandExists("gst-launch-1.0")) {
    return false;
  }
  const std::string wav = TempPath(".wav");
  gchar* cmd = g_strdup_printf(
      "gst-launch-1.0 -q uridecodebin uri=\"%s\" ! audioconvert ! audioresample ! "
      "audio/x-raw,format=S16LE,rate=%d,channels=%d ! wavenc ! filesink "
      "location=\"%s\"",
      input_uri.c_str(), sample_rate, channels, wav.c_str());
  const int rc = system(cmd);
  g_free(cmd);
  if (rc != 0) {
    unlink(wav.c_str());
    return false;
  }
  std::vector<uint8_t> wav_bytes;
  const bool ok = ReadFile(wav, &wav_bytes);
  unlink(wav.c_str());
  if (!ok) {
    return false;
  }
  // WAV decode is handled by the caller through ParseWav after we return bytes?
  // Keep PCM extraction here.
  if (wav_bytes.size() < 44) {
    return false;
  }
  size_t offset = 12;
  int rate = sample_rate;
  int ch = channels;
  uint16_t bits = 16;
  size_t data_off = 0;
  size_t data_len = 0;
  while (offset + 8 <= wav_bytes.size()) {
    const char* id = reinterpret_cast<const char*>(wav_bytes.data() + offset);
    uint32_t sz = 0;
    memcpy(&sz, wav_bytes.data() + offset + 4, 4);
    offset += 8;
    if (offset + sz > wav_bytes.size()) {
      break;
    }
    if (memcmp(id, "fmt ", 4) == 0 && sz >= 16) {
      uint16_t wav_ch = 0;
      uint32_t wav_rate = 0;
      memcpy(&wav_ch, wav_bytes.data() + offset + 2, 2);
      memcpy(&wav_rate, wav_bytes.data() + offset + 4, 4);
      memcpy(&bits, wav_bytes.data() + offset + 14, 2);
      ch = wav_ch;
      rate = static_cast<int>(wav_rate);
    } else if (memcmp(id, "data", 4) == 0) {
      data_off = offset;
      data_len = sz;
      break;
    }
    offset += sz + (sz & 1);
  }
  if (data_len == 0 || bits != 16) {
    return false;
  }
  pcm->assign(wav_bytes.begin() + static_cast<long>(data_off),
              wav_bytes.begin() + static_cast<long>(data_off + data_len));
  *out_rate = rate;
  *out_channels = ch;
  return true;
}

bool ParseWav(const std::vector<uint8_t>& wav, std::vector<uint8_t>* pcm,
              int* rate, int* channels) {
  if (wav.size() < 44 || memcmp(wav.data(), "RIFF", 4) != 0) {
    return false;
  }
  size_t offset = 12;
  uint16_t bits = 16;
  size_t data_off = 0;
  size_t data_len = 0;
  while (offset + 8 <= wav.size()) {
    const char* id = reinterpret_cast<const char*>(wav.data() + offset);
    uint32_t sz = 0;
    memcpy(&sz, wav.data() + offset + 4, 4);
    offset += 8;
    if (offset + sz > wav.size()) {
      break;
    }
    if (memcmp(id, "fmt ", 4) == 0 && sz >= 16) {
      uint16_t ch = 0;
      uint32_t sr = 0;
      uint16_t bps = 0;
      memcpy(&ch, wav.data() + offset + 2, 2);
      memcpy(&sr, wav.data() + offset + 4, 4);
      memcpy(&bps, wav.data() + offset + 14, 2);
      *channels = ch;
      *rate = static_cast<int>(sr);
      bits = bps;
    } else if (memcmp(id, "data", 4) == 0) {
      data_off = offset;
      data_len = sz;
      break;
    }
    offset += sz + (sz & 1);
  }
  if (data_len == 0 || bits != 16) {
    return false;
  }
  pcm->assign(wav.begin() + static_cast<long>(data_off),
              wav.begin() + static_cast<long>(data_off + data_len));
  return true;
}

void WriteWavHeader(std::ofstream& out, int sample_rate, int channels,
                    uint32_t data_bytes) {
  const uint16_t ch = static_cast<uint16_t>(channels);
  const uint32_t sr = static_cast<uint32_t>(sample_rate);
  const uint16_t bits = 16;
  const uint32_t byte_rate = sr * ch * bits / 8;
  const uint16_t block_align = static_cast<uint16_t>(ch * bits / 8);
  const uint32_t riff_size = 36 + data_bytes;
  out.write("RIFF", 4);
  out.write(reinterpret_cast<const char*>(&riff_size), 4);
  out.write("WAVEfmt ", 8);
  const uint32_t fmt_size = 16;
  const uint16_t audio_format = 1;
  out.write(reinterpret_cast<const char*>(&fmt_size), 4);
  out.write(reinterpret_cast<const char*>(&audio_format), 2);
  out.write(reinterpret_cast<const char*>(&ch), 2);
  out.write(reinterpret_cast<const char*>(&sr), 4);
  out.write(reinterpret_cast<const char*>(&byte_rate), 4);
  out.write(reinterpret_cast<const char*>(&block_align), 2);
  out.write(reinterpret_cast<const char*>(&bits), 2);
  out.write("data", 4);
  out.write(reinterpret_cast<const char*>(&data_bytes), 4);
}

FlValue* Lookup(FlValue* args, const char* key) {
  if (args == nullptr || fl_value_get_type(args) != FL_VALUE_TYPE_MAP) {
    return nullptr;
  }
  return fl_value_lookup_string(args, key);
}

int64_t AsInt(FlValue* v, int64_t fallback = 0) {
  if (v == nullptr) {
    return fallback;
  }
  if (fl_value_get_type(v) == FL_VALUE_TYPE_INT) {
    return fl_value_get_int(v);
  }
  return fallback;
}

double AsDouble(FlValue* v, double fallback = 0) {
  if (v == nullptr) {
    return fallback;
  }
  if (fl_value_get_type(v) == FL_VALUE_TYPE_FLOAT) {
    return fl_value_get_float(v);
  }
  if (fl_value_get_type(v) == FL_VALUE_TYPE_INT) {
    return static_cast<double>(fl_value_get_int(v));
  }
  return fallback;
}

bool AsBool(FlValue* v, bool fallback = false) {
  if (v == nullptr) {
    return fallback;
  }
  if (fl_value_get_type(v) == FL_VALUE_TYPE_BOOL) {
    return fl_value_get_bool(v);
  }
  return fallback;
}

std::string AsString(FlValue* v) {
  if (v == nullptr || fl_value_get_type(v) != FL_VALUE_TYPE_STRING) {
    return "";
  }
  return fl_value_get_string(v);
}

std::vector<uint8_t> AsBytes(FlValue* v) {
  std::vector<uint8_t> out;
  if (v == nullptr || fl_value_get_type(v) != FL_VALUE_TYPE_UINT8_LIST) {
    return out;
  }
  const uint8_t* data = fl_value_get_uint8_list(v);
  const size_t len = fl_value_get_length(v);
  out.assign(data, data + len);
  return out;
}

struct CallbackJob {
  FlMethodChannel* channel = nullptr;
  std::string method;
  FlValue* args = nullptr;
};

gboolean InvokeOnMain(gpointer data) {
  auto* job = static_cast<CallbackJob*>(data);
  fl_method_channel_invoke_method(job->channel, job->method.c_str(), job->args,
                                  nullptr, nullptr, nullptr);
  g_object_unref(job->channel);
  fl_value_unref(job->args);
  delete job;
  return G_SOURCE_REMOVE;
}

void InvokeDart(FlMethodChannel* channel, const char* method, FlValue* args) {
  auto* job = new CallbackJob();
  job->channel = FL_METHOD_CHANNEL(g_object_ref(channel));
  job->method = method;
  job->args = fl_value_ref(args);
  g_idle_add(InvokeOnMain, job);
}

FlValue* CallbackMap(int slot, int state, bool success) {
  FlValue* map = fl_value_new_map();
  fl_value_set_string_take(map, "slotNo", fl_value_new_int(slot));
  fl_value_set_string_take(map, "state", fl_value_new_int(state));
  fl_value_set_string_take(map, "success", fl_value_new_bool(success));
  return map;
}

class PlayerSession {
 public:
  PlayerSession(int slot, FlMethodChannel* channel)
      : slot_(slot), channel_(FL_METHOD_CHANNEL(g_object_ref(channel))) {}

  ~PlayerSession() {
    StopInternal(false);
    g_object_unref(channel_);
  }

  int state() const { return state_; }

  bool Open() {
    state_ = kStateStopped;
    FlValue* args = CallbackMap(slot_, state_, true);
    InvokeDart(channel_, "openPlayerCompleted", args);
    fl_value_unref(args);
    return true;
  }

  void Close() { StopInternal(false); }

  bool StartStream(int sample_rate, int channels, int buffer_size) {
    StopInternal(false);
    sample_rate_ = sample_rate > 0 ? sample_rate : 16000;
    channels_ = channels > 0 ? channels : 1;
    buffer_size_ = buffer_size > 0 ? buffer_size : 8192;
    stream_mode_ = true;
    if (!OpenPlayback()) {
      return false;
    }
    state_ = kStatePlaying;
    stop_flag_ = false;
    worker_ = std::thread([this]() { StreamLoop(); });
    NotifyStart(0);
    NotifyNeedFood(buffer_size_);
    return true;
  }

  bool StartBuffer(const std::vector<uint8_t>& pcm, int sample_rate, int channels) {
    StopInternal(false);
    sample_rate_ = sample_rate;
    channels_ = channels;
    stream_mode_ = false;
    pcm_ = pcm;
    play_pos_ = 0;
    if (!OpenPlayback()) {
      return false;
    }
    state_ = kStatePlaying;
    stop_flag_ = false;
    worker_ = std::thread([this]() { BufferLoop(); });
    const int duration_ms =
        sample_rate_ > 0 && channels_ > 0
            ? static_cast<int>((pcm_.size() / (2 * channels_)) * 1000 / sample_rate_)
            : 0;
    NotifyStart(duration_ms);
    return true;
  }

  int Feed(const std::vector<uint8_t>& data) {
    if (!stream_mode_ || state_ == kStateStopped) {
      return 0;
    }
    std::lock_guard<std::mutex> lock(mu_);
    queue_.insert(queue_.end(), data.begin(), data.end());
    cv_.notify_all();
    return static_cast<int>(data.size());
  }

  void Pause() {
    if (state_ == kStatePlaying) {
      state_ = kStatePaused;
    }
  }

  void Resume() {
    if (state_ == kStatePaused) {
      state_ = kStatePlaying;
      cv_.notify_all();
    }
  }

  void Stop() { StopInternal(true); }

  void SetVolume(double volume) {
    if (volume < 0) {
      volume = 0;
    }
    if (volume > 1) {
      volume = 1;
    }
    volume_ = volume;
  }

  std::unordered_map<std::string, int64_t> Progress() const {
    const int64_t bytes_per_ms =
        sample_rate_ > 0 && channels_ > 0 ? (sample_rate_ * channels_ * 2) / 1000 : 0;
    int64_t pos = 0;
    int64_t dur = 0;
    if (!stream_mode_ && bytes_per_ms > 0) {
      pos = static_cast<int64_t>(play_pos_) / bytes_per_ms;
      dur = static_cast<int64_t>(pcm_.size()) / bytes_per_ms;
    }
    return {{"duration", dur}, {"position", pos}};
  }

 private:
  bool OpenPlayback() {
    PulseApi& api = Pulse();
    if (!api.ok) {
      return false;
    }
    PaSampleSpec spec{kPaSampleS16Le, static_cast<uint32_t>(sample_rate_),
                      static_cast<uint8_t>(channels_)};
    int error = 0;
    playback_ = api.simple_new(nullptr, "Hesabix", kPaStreamPlayback, nullptr,
                               "playback", &spec, nullptr, nullptr, &error);
    return playback_ != nullptr;
  }

  void ClosePlayback() {
    if (playback_ != nullptr) {
      Pulse().simple_free(playback_);
      playback_ = nullptr;
    }
  }

  void ApplyVolume(uint8_t* data, size_t len) const {
    if (volume_ >= 0.999) {
      return;
    }
    auto* samples = reinterpret_cast<int16_t*>(data);
    const size_t count = len / 2;
    for (size_t i = 0; i < count; ++i) {
      samples[i] = static_cast<int16_t>(samples[i] * volume_);
    }
  }

  void StreamLoop() {
    while (!stop_flag_) {
      std::vector<uint8_t> chunk;
      {
        std::unique_lock<std::mutex> lock(mu_);
        cv_.wait_for(lock, std::chrono::milliseconds(20), [this]() {
          return stop_flag_ || (!queue_.empty() && state_ == kStatePlaying);
        });
        if (stop_flag_) {
          break;
        }
        if (state_ != kStatePlaying || queue_.empty()) {
          continue;
        }
        const size_t n = std::min(queue_.size(), static_cast<size_t>(buffer_size_));
        chunk.assign(queue_.begin(), queue_.begin() + static_cast<long>(n));
        queue_.erase(queue_.begin(), queue_.begin() + static_cast<long>(n));
      }
      ApplyVolume(chunk.data(), chunk.size());
      int error = 0;
      Pulse().simple_write(playback_, chunk.data(), chunk.size(), &error);
      if (queue_.size() < static_cast<size_t>(buffer_size_ * 2)) {
        NotifyNeedFood(buffer_size_);
      }
    }
  }

  void BufferLoop() {
    const size_t frame = static_cast<size_t>(channels_ * 2);
    while (!stop_flag_ && play_pos_ < pcm_.size()) {
      if (state_ == kStatePaused) {
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
        continue;
      }
      const size_t remain = pcm_.size() - play_pos_;
      size_t n = std::min(remain, static_cast<size_t>(buffer_size_));
      n -= n % frame;
      if (n == 0) {
        break;
      }
      std::vector<uint8_t> chunk(pcm_.begin() + static_cast<long>(play_pos_),
                                 pcm_.begin() + static_cast<long>(play_pos_ + n));
      ApplyVolume(chunk.data(), chunk.size());
      int error = 0;
      Pulse().simple_write(playback_, chunk.data(), chunk.size(), &error);
      play_pos_ += n;
    }
    if (!stop_flag_) {
      Pulse().simple_drain(playback_, nullptr);
      state_ = kStateStopped;
      FlValue* args = CallbackMap(slot_, state_, true);
      fl_value_set_string_take(args, "arg", fl_value_new_int(state_));
      InvokeDart(channel_, "audioPlayerFinishedPlaying", args);
      fl_value_unref(args);
    }
  }

  void StopInternal(bool notify) {
    stop_flag_ = true;
    cv_.notify_all();
    if (worker_.joinable()) {
      worker_.join();
    }
    if (playback_ != nullptr) {
      Pulse().simple_flush(playback_, nullptr);
    }
    ClosePlayback();
    {
      std::lock_guard<std::mutex> lock(mu_);
      queue_.clear();
    }
    pcm_.clear();
    play_pos_ = 0;
    stream_mode_ = false;
    state_ = kStateStopped;
    if (notify) {
      FlValue* args = CallbackMap(slot_, state_, true);
      InvokeDart(channel_, "stopPlayerCompleted", args);
      fl_value_unref(args);
    }
  }

  void NotifyStart(int duration_ms) {
    FlValue* args = CallbackMap(slot_, state_, true);
    fl_value_set_string_take(args, "duration", fl_value_new_int(duration_ms));
    InvokeDart(channel_, "startPlayerCompleted", args);
    fl_value_unref(args);
  }

  void NotifyNeedFood(int len) {
    FlValue* args = CallbackMap(slot_, state_, true);
    fl_value_set_string_take(args, "arg", fl_value_new_int(len));
    InvokeDart(channel_, "needSomeFood", args);
    fl_value_unref(args);
  }

  int slot_;
  FlMethodChannel* channel_;
  int state_ = kStateStopped;
  int sample_rate_ = 16000;
  int channels_ = 1;
  int buffer_size_ = 8192;
  double volume_ = 1.0;
  bool stream_mode_ = false;
  void* playback_ = nullptr;
  std::vector<uint8_t> pcm_;
  size_t play_pos_ = 0;
  std::vector<uint8_t> queue_;
  std::mutex mu_;
  std::condition_variable cv_;
  std::thread worker_;
  std::atomic<bool> stop_flag_{false};
};

class RecorderSession {
 public:
  RecorderSession(int slot, FlMethodChannel* channel)
      : slot_(slot), channel_(FL_METHOD_CHANNEL(g_object_ref(channel))) {}

  ~RecorderSession() {
    StopInternal(false);
    g_object_unref(channel_);
  }

  int state() const { return recording_ ? 1 : 0; }

  bool Open() {
    FlValue* args = CallbackMap(slot_, 0, true);
    InvokeDart(channel_, "openRecorderCompleted", args);
    fl_value_unref(args);
    return true;
  }

  void Close() { StopInternal(false); }

  bool Start(int sample_rate, int channels, int buffer_size, bool to_stream,
             const std::string& path, int codec) {
    StopInternal(false);
    sample_rate_ = sample_rate > 0 ? sample_rate : 16000;
    channels_ = channels > 0 ? channels : 1;
    buffer_size_ = buffer_size > 0 ? buffer_size : 8192;
    to_stream_ = to_stream;
    path_ = path;
    codec_ = codec;
    recorded_.clear();
    PulseApi& api = Pulse();
    if (!api.ok) {
      return false;
    }
    PaSampleSpec spec{kPaSampleS16Le, static_cast<uint32_t>(sample_rate_),
                      static_cast<uint8_t>(channels_)};
    int error = 0;
    capture_ = api.simple_new(nullptr, "Hesabix", kPaStreamRecord, nullptr,
                              "record", &spec, nullptr, nullptr, &error);
    if (capture_ == nullptr) {
      return false;
    }
    recording_ = true;
    paused_ = false;
    stop_flag_ = false;
    worker_ = std::thread([this]() { RecordLoop(); });
    FlValue* args = CallbackMap(slot_, state(), true);
    InvokeDart(channel_, "startRecorderCompleted", args);
    fl_value_unref(args);
    return true;
  }

  void Pause() { paused_ = true; }
  void Resume() { paused_ = false; }

  std::string Stop() {
    StopInternal(true);
    return path_;
  }

 private:
  void RecordLoop() {
    std::vector<uint8_t> buf(static_cast<size_t>(buffer_size_));
    auto started = std::chrono::steady_clock::now();
    while (!stop_flag_) {
      int error = 0;
      if (Pulse().simple_read(capture_, buf.data(), buf.size(), &error) < 0) {
        break;
      }
      if (paused_) {
        continue;
      }
      if (to_stream_) {
        FlValue* args = CallbackMap(slot_, state(), true);
        fl_value_set_string_take(
            args, "data",
            fl_value_new_uint8_list(buf.data(), buf.size()));
        InvokeDart(channel_, "recordingData", args);
        fl_value_unref(args);
      } else {
        recorded_.insert(recorded_.end(), buf.begin(), buf.end());
      }
      if (subscription_ms_ > 0) {
        const auto now = std::chrono::steady_clock::now();
        const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                                 now - started)
                                 .count();
        FlValue* args = CallbackMap(slot_, state(), true);
        fl_value_set_string_take(args, "duration", fl_value_new_int(elapsed));
        fl_value_set_string_take(args, "dbPeakLevel", fl_value_new_float(0));
        InvokeDart(channel_, "updateRecorderProgress", args);
        fl_value_unref(args);
      }
    }
  }

  void StopInternal(bool notify) {
    stop_flag_ = true;
    if (worker_.joinable()) {
      worker_.join();
    }
    if (capture_ != nullptr) {
      Pulse().simple_free(capture_);
      capture_ = nullptr;
    }
    recording_ = false;
    if (!to_stream_ && !path_.empty()) {
      SaveFile();
    }
    if (notify) {
      FlValue* args = CallbackMap(slot_, 0, true);
      fl_value_set_string_take(args, "arg", fl_value_new_string(path_.c_str()));
      InvokeDart(channel_, "stopRecorderCompleted", args);
      fl_value_unref(args);
    }
  }

  void SaveFile() {
    if (codec_ == kCodecPcm16Wav || codec_ == kCodecPcm16 ||
        codec_ == kCodecDefault) {
      std::ofstream out(path_, std::ios::binary);
      if (!out) {
        return;
      }
      WriteWavHeader(out, sample_rate_, channels_,
                     static_cast<uint32_t>(recorded_.size()));
      out.write(reinterpret_cast<const char*>(recorded_.data()),
                static_cast<std::streamsize>(recorded_.size()));
      return;
    }
    const std::string wav = TempPath(".wav");
    {
      std::ofstream out(wav, std::ios::binary);
      if (!out) {
        return;
      }
      WriteWavHeader(out, sample_rate_, channels_,
                     static_cast<uint32_t>(recorded_.size()));
      out.write(reinterpret_cast<const char*>(recorded_.data()),
                static_cast<std::streamsize>(recorded_.size()));
    }
    if (codec_ == kCodecAacAdts &&
        AvEncodeAacFile(path_, recorded_, sample_rate_, channels_, 128000)) {
      unlink(wav.c_str());
      return;
    }
    const char* encoder = nullptr;
    const char* mux = "";
    if (codec_ == kCodecAacAdts && GstHasElement("fdkaacenc")) {
      encoder = "fdkaacenc";
      mux = "! aacparse ";
    } else if (codec_ == kCodecAacAdts && GstHasElement("avenc_aac")) {
      encoder = "avenc_aac";
      mux = "! aacparse ";
    } else if (codec_ == kCodecMp3 && GstHasElement("lamemp3enc")) {
      encoder = "lamemp3enc";
    }
    if (encoder == nullptr) {
      unlink(wav.c_str());
      return;
    }
    gchar* cmd = g_strdup_printf(
        "gst-launch-1.0 -q filesrc location=\"%s\" ! wavparse ! audioconvert ! "
        "%s %s! filesink location=\"%s\"",
        wav.c_str(), encoder, mux, path_.c_str());
    system(cmd);
    g_free(cmd);
    unlink(wav.c_str());
  }

  int slot_;
  FlMethodChannel* channel_;
  int sample_rate_ = 16000;
  int channels_ = 1;
  int buffer_size_ = 8192;
  int codec_ = kCodecPcm16;
  int subscription_ms_ = 0;
  bool to_stream_ = false;
  bool recording_ = false;
  bool paused_ = false;
  std::string path_;
  std::vector<uint8_t> recorded_;
  void* capture_ = nullptr;
  std::thread worker_;
  std::atomic<bool> stop_flag_{false};

 public:
  void set_subscription_ms(int ms) { subscription_ms_ = ms; }
};

struct PluginState {
  FlMethodChannel* player_channel = nullptr;
  FlMethodChannel* recorder_channel = nullptr;
  std::unordered_map<int, PlayerSession*> players;
  std::unordered_map<int, RecorderSession*> recorders;
};

PluginState* g_state = nullptr;

PlayerSession* GetPlayer(int slot, bool create) {
  auto it = g_state->players.find(slot);
  if (it != g_state->players.end()) {
    return it->second;
  }
  if (!create) {
    return nullptr;
  }
  auto* session = new PlayerSession(slot, g_state->player_channel);
  g_state->players[slot] = session;
  return session;
}

RecorderSession* GetRecorder(int slot, bool create) {
  auto it = g_state->recorders.find(slot);
  if (it != g_state->recorders.end()) {
    return it->second;
  }
  if (!create) {
    return nullptr;
  }
  auto* session = new RecorderSession(slot, g_state->recorder_channel);
  g_state->recorders[slot] = session;
  return session;
}

void RespondInt(FlMethodCall* call, int64_t value) {
  g_autoptr(FlMethodResponse) response =
      FL_METHOD_RESPONSE(fl_method_success_response_new(fl_value_new_int(value)));
  fl_method_call_respond(call, response, nullptr);
}

void RespondBool(FlMethodCall* call, bool value) {
  g_autoptr(FlMethodResponse) response = FL_METHOD_RESPONSE(
      fl_method_success_response_new(fl_value_new_bool(value)));
  fl_method_call_respond(call, response, nullptr);
}

void RespondString(FlMethodCall* call, const char* value) {
  g_autoptr(FlMethodResponse) response = FL_METHOD_RESPONSE(
      fl_method_success_response_new(fl_value_new_string(value)));
  fl_method_call_respond(call, response, nullptr);
}

void RespondError(FlMethodCall* call, const char* message) {
  g_autoptr(FlMethodResponse) response = FL_METHOD_RESPONSE(
      fl_method_error_response_new("ERR_UNKNOWN", message, nullptr));
  fl_method_call_respond(call, response, nullptr);
}

bool DecodeSource(FlValue* args, std::vector<uint8_t>* pcm, int* rate,
                  int* channels) {
  const int codec = static_cast<int>(AsInt(Lookup(args, "codec"), kCodecDefault));
  const int req_rate = static_cast<int>(AsInt(Lookup(args, "sampleRate"), 44100));
  const int req_channels =
      static_cast<int>(AsInt(Lookup(args, "numChannels"), 1));
  *rate = req_rate > 0 ? req_rate : 44100;
  *channels = req_channels > 0 ? req_channels : 1;

  std::vector<uint8_t> buffer = AsBytes(Lookup(args, "fromDataBuffer"));
  std::string uri = AsString(Lookup(args, "fromURI"));

  if (!buffer.empty()) {
    if (codec == kCodecPcm16) {
      *pcm = buffer;
      return true;
    }
    if (codec == kCodecPcm16Wav ||
        (buffer.size() > 12 && memcmp(buffer.data(), "RIFF", 4) == 0)) {
      return ParseWav(buffer, pcm, rate, channels);
    }
    const std::string tmp = TempPath(".bin");
    if (!WriteFile(tmp, buffer.data(), buffer.size())) {
      return false;
    }
    bool ok = AvDecodeToPcm(tmp, pcm, rate, channels);
    if (!ok) {
      ok = DecodeWithGst(FileUri(tmp), *rate, *channels, pcm, rate, channels);
    }
    unlink(tmp.c_str());
    return ok;
  }

  if (!uri.empty()) {
    if (codec == kCodecPcm16Wav || uri.find(".wav") != std::string::npos) {
      if (uri.rfind("http://", 0) != 0 && uri.rfind("https://", 0) != 0) {
        std::vector<uint8_t> wav;
        std::string path = uri;
        if (path.rfind("file://", 0) == 0) {
          path = path.substr(7);
        }
        if (ReadFile(path, &wav) && ParseWav(wav, pcm, rate, channels)) {
          return true;
        }
      }
    }
    std::string path = uri;
    if (path.rfind("file://", 0) == 0) {
      path = path.substr(7);
    }
    if (AvDecodeToPcm(path, pcm, rate, channels)) {
      return true;
    }
    return DecodeWithGst(FileUri(uri), *rate, *channels, pcm, rate, channels);
  }

  return false;
}

void HandlePlayer(FlMethodCall* call) {
  const gchar* method = fl_method_call_get_name(call);
  FlValue* args = fl_method_call_get_args(call);
  const int slot = static_cast<int>(AsInt(Lookup(args, "slotNo"), 0));

  if (strcmp(method, "resetPlugin") == 0) {
    for (auto& kv : g_state->players) {
      delete kv.second;
    }
    g_state->players.clear();
    RespondInt(call, 0);
    return;
  }
  if (strcmp(method, "setLogLevel") == 0) {
    RespondInt(call, 0);
    return;
  }
  if (strcmp(method, "openPlayer") == 0) {
    PlayerSession* player = GetPlayer(slot, true);
    if (!player->Open()) {
      RespondError(call, "Failure to open player");
      return;
    }
    RespondInt(call, player->state());
    return;
  }

  PlayerSession* player = GetPlayer(slot, false);
  if (player == nullptr) {
    RespondError(call, "Player session missing");
    return;
  }

  if (strcmp(method, "closePlayer") == 0) {
    player->Close();
    RespondInt(call, player->state());
  } else if (strcmp(method, "getPlayerState") == 0) {
    RespondInt(call, player->state());
  } else if (strcmp(method, "isDecoderSupported") == 0) {
    const int codec = static_cast<int>(AsInt(Lookup(args, "codec"), 0));
    const bool ok = codec == kCodecDefault || codec == kCodecPcm16 ||
                    codec == kCodecPcm16Wav || codec == kCodecMp3 ||
                    codec == kCodecAacAdts || Av().ok ||
                    CommandExists("gst-launch-1.0");
    RespondBool(call, ok);
  } else if (strcmp(method, "startPlayer") == 0) {
    const bool has_buffer = Lookup(args, "fromDataBuffer") != nullptr &&
                            fl_value_get_type(Lookup(args, "fromDataBuffer")) ==
                                FL_VALUE_TYPE_UINT8_LIST;
    const std::string uri = AsString(Lookup(args, "fromURI"));
    bool ok = false;
    if (!has_buffer && uri.empty()) {
      const int rate = static_cast<int>(AsInt(Lookup(args, "sampleRate"), 16000));
      const int channels =
          static_cast<int>(AsInt(Lookup(args, "numChannels"), 1));
      const int buffer =
          static_cast<int>(AsInt(Lookup(args, "bufferSize"), 8192));
      ok = player->StartStream(rate, channels, buffer);
    } else {
      std::vector<uint8_t> pcm;
      int rate = 44100;
      int channels = 1;
      ok = DecodeSource(args, &pcm, &rate, &channels) &&
           player->StartBuffer(pcm, rate, channels);
    }
    if (!ok) {
      RespondError(call, "Cannot start player");
      return;
    }
    RespondInt(call, player->state());
  } else if (strcmp(method, "feed") == 0) {
    RespondInt(call, player->Feed(AsBytes(Lookup(args, "data"))));
  } else if (strcmp(method, "stopPlayer") == 0) {
    player->Stop();
    RespondInt(call, player->state());
  } else if (strcmp(method, "pausePlayer") == 0) {
    player->Pause();
    FlValue* cb = CallbackMap(slot, player->state(), true);
    InvokeDart(g_state->player_channel, "pausePlayerCompleted", cb);
    fl_value_unref(cb);
    RespondInt(call, player->state());
  } else if (strcmp(method, "resumePlayer") == 0) {
    player->Resume();
    FlValue* cb = CallbackMap(slot, player->state(), true);
    InvokeDart(g_state->player_channel, "resumePlayerCompleted", cb);
    fl_value_unref(cb);
    RespondInt(call, player->state());
  } else if (strcmp(method, "setVolume") == 0 ||
             strcmp(method, "setVolumePan") == 0) {
    player->SetVolume(AsDouble(Lookup(args, "volume"), 1.0));
    RespondInt(call, player->state());
  } else if (strcmp(method, "setSpeed") == 0 ||
             strcmp(method, "seekToPlayer") == 0 ||
             strcmp(method, "setSubscriptionDuration") == 0) {
    RespondInt(call, player->state());
  } else if (strcmp(method, "getProgress") == 0) {
    auto progress = player->Progress();
    FlValue* map = fl_value_new_map();
    fl_value_set_string_take(map, "duration",
                             fl_value_new_int(progress["duration"]));
    fl_value_set_string_take(map, "position",
                             fl_value_new_int(progress["position"]));
    g_autoptr(FlMethodResponse) response =
        FL_METHOD_RESPONSE(fl_method_success_response_new(map));
    fl_method_call_respond(call, response, nullptr);
  } else if (strcmp(method, "getResourcePath") == 0) {
    RespondString(call, "");
  } else {
    g_autoptr(FlMethodResponse) response =
        FL_METHOD_RESPONSE(fl_method_not_implemented_response_new());
    fl_method_call_respond(call, response, nullptr);
  }
}

void HandleRecorder(FlMethodCall* call) {
  const gchar* method = fl_method_call_get_name(call);
  FlValue* args = fl_method_call_get_args(call);
  const int slot = static_cast<int>(AsInt(Lookup(args, "slotNo"), 0));

  if (strcmp(method, "resetPlugin") == 0) {
    for (auto& kv : g_state->recorders) {
      delete kv.second;
    }
    g_state->recorders.clear();
    RespondString(call, "reset");
    return;
  }
  if (strcmp(method, "setLogLevel") == 0) {
    RespondString(call, "ok");
    return;
  }
  if (strcmp(method, "openRecorder") == 0) {
    RecorderSession* recorder = GetRecorder(slot, true);
    if (!recorder->Open()) {
      RespondError(call, "Failure to open recorder");
      return;
    }
    RespondString(call, "openRecorder");
    return;
  }

  RecorderSession* recorder = GetRecorder(slot, false);
  if (recorder == nullptr) {
    RespondError(call, "Recorder session missing");
    return;
  }

  if (strcmp(method, "closeRecorder") == 0) {
    recorder->Close();
    RespondString(call, "closeRecorder");
  } else if (strcmp(method, "isEncoderSupported") == 0) {
    const int codec = static_cast<int>(AsInt(Lookup(args, "codec"), 0));
    bool ok = codec == kCodecDefault || codec == kCodecPcm16 ||
              codec == kCodecPcm16Wav;
    if (codec == kCodecMp3) {
      ok = GstHasElement("lamemp3enc");
    } else if (codec == kCodecAacAdts) {
      ok = AvHasAacEncoder() || GstHasElement("fdkaacenc") ||
           GstHasElement("avenc_aac");
    }
    RespondBool(call, ok);
  } else if (strcmp(method, "startRecorder") == 0) {
    const int rate = static_cast<int>(AsInt(Lookup(args, "sampleRate"), 16000));
    const int channels =
        static_cast<int>(AsInt(Lookup(args, "numChannels"), 1));
    const int buffer = static_cast<int>(AsInt(Lookup(args, "bufferSize"), 8192));
    const bool to_stream = AsBool(Lookup(args, "toStream"), false);
    const int codec = static_cast<int>(AsInt(Lookup(args, "codec"), kCodecPcm16));
    const std::string path = AsString(Lookup(args, "path"));
    if (!recorder->Start(rate, channels, buffer, to_stream, path, codec)) {
      RespondError(call, "Cannot start recorder");
      return;
    }
    RespondString(call, "Media Recorder is started");
  } else if (strcmp(method, "stopRecorder") == 0) {
    recorder->Stop();
    RespondString(call, "Media Recorder is closed");
  } else if (strcmp(method, "pauseRecorder") == 0) {
    recorder->Pause();
    FlValue* cb = CallbackMap(slot, recorder->state(), true);
    InvokeDart(g_state->recorder_channel, "pauseRecorderCompleted", cb);
    fl_value_unref(cb);
    RespondString(call, "Recorder is paused");
  } else if (strcmp(method, "resumeRecorder") == 0) {
    recorder->Resume();
    FlValue* cb = CallbackMap(slot, recorder->state(), true);
    InvokeDart(g_state->recorder_channel, "resumeRecorderCompleted", cb);
    fl_value_unref(cb);
    RespondString(call, "Recorder is resumed");
  } else if (strcmp(method, "setSubscriptionDuration") == 0) {
    recorder->set_subscription_ms(
        static_cast<int>(AsInt(Lookup(args, "duration"), 0)));
    RespondString(call, "ok");
  } else if (strcmp(method, "deleteRecord") == 0) {
    const std::string path = AsString(Lookup(args, "path"));
    RespondBool(call, unlink(path.c_str()) == 0);
  } else if (strcmp(method, "getRecordURL") == 0) {
    RespondString(call, AsString(Lookup(args, "path")).c_str());
  } else {
    g_autoptr(FlMethodResponse) response =
        FL_METHOD_RESPONSE(fl_method_not_implemented_response_new());
    fl_method_call_respond(call, response, nullptr);
  }
}

void PlayerMethodCb(FlMethodChannel* channel, FlMethodCall* call,
                    gpointer user_data) {
  HandlePlayer(call);
}

void RecorderMethodCb(FlMethodChannel* channel, FlMethodCall* call,
                      gpointer user_data) {
  HandleRecorder(call);
}

}  // namespace

void flutter_sound_plugin_register_with_registrar(FlPluginRegistrar* registrar) {
  if (g_state == nullptr) {
    g_state = new PluginState();
  }
  g_autoptr(FlStandardMethodCodec) codec = fl_standard_method_codec_new();
  g_state->player_channel = fl_method_channel_new(
      fl_plugin_registrar_get_messenger(registrar),
      "xyz.canardoux.flutter_sound_player", FL_METHOD_CODEC(codec));
  fl_method_channel_set_method_call_handler(g_state->player_channel, PlayerMethodCb,
                                            nullptr, nullptr);
  g_state->recorder_channel = fl_method_channel_new(
      fl_plugin_registrar_get_messenger(registrar),
      "xyz.canardoux.flutter_sound_recorder", FL_METHOD_CODEC(codec));
  fl_method_channel_set_method_call_handler(
      g_state->recorder_channel, RecorderMethodCb, nullptr, nullptr);
}
