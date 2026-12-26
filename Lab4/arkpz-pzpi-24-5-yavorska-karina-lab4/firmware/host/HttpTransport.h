// Plain HTTP/1.1 client over POSIX sockets for the host simulator.
// (The ESP32 firmware uses HTTPClient with TLS instead.)
#pragma once

#include <string>

#include "Platform.h"

namespace aquazone {

class HttpTransport : public Transport {
 public:
  void configure(const std::string& baseUrl, const std::string& deviceToken) override;
  HttpResponse send(const char* method, const std::string& path,
                    const std::string& body) override;

 private:
  std::string host_;
  std::string port_ = "80";
  std::string basePath_;
  std::string token_;
};

}  // namespace aquazone
