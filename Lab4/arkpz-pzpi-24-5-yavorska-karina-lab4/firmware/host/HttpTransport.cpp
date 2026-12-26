#include "HttpTransport.h"

#include <netdb.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

#include <cstdlib>
#include <cstring>

namespace aquazone {

namespace {

const int kTimeoutSeconds = 5;
const int kNetworkError = -1;

// Decodes a "Transfer-Encoding: chunked" body.
std::string unchunk(const std::string& body) {
  std::string out;
  size_t pos = 0;
  while (pos < body.size()) {
    size_t lineEnd = body.find("\r\n", pos);
    if (lineEnd == std::string::npos) break;
    size_t size = std::strtoul(body.substr(pos, lineEnd - pos).c_str(), nullptr, 16);
    if (size == 0) break;
    out += body.substr(lineEnd + 2, size);
    pos = lineEnd + 2 + size + 2;
  }
  return out;
}

}  // namespace

void HttpTransport::configure(const std::string& baseUrl, const std::string& deviceToken) {
  token_ = deviceToken;
  std::string rest = baseUrl;
  const std::string scheme = "http://";
  if (rest.compare(0, scheme.size(), scheme) == 0) rest = rest.substr(scheme.size());
  size_t slash = rest.find('/');
  basePath_ = slash == std::string::npos ? "" : rest.substr(slash);
  if (!basePath_.empty() && basePath_.back() == '/') basePath_.pop_back();
  std::string authority = rest.substr(0, slash);
  size_t colon = authority.find(':');
  host_ = authority.substr(0, colon);
  port_ = colon == std::string::npos ? "80" : authority.substr(colon + 1);
}

HttpResponse HttpTransport::send(const char* method, const std::string& path,
                                 const std::string& body) {
  HttpResponse response;
  response.status = kNetworkError;
  addrinfo hints{};
  hints.ai_family = AF_UNSPEC;
  hints.ai_socktype = SOCK_STREAM;
  addrinfo* address = nullptr;
  if (getaddrinfo(host_.c_str(), port_.c_str(), &hints, &address) != 0) return response;
  int fd = socket(address->ai_family, address->ai_socktype, address->ai_protocol);
  timeval timeout{kTimeoutSeconds, 0};
  if (fd >= 0) {
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof timeout);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof timeout);
  }
  bool connected = fd >= 0 && connect(fd, address->ai_addr, address->ai_addrlen) == 0;
  freeaddrinfo(address);
  if (!connected) {
    if (fd >= 0) close(fd);
    return response;
  }
  std::string request = std::string(method) + " " + basePath_ + path + " HTTP/1.1\r\n" +
                        "Host: " + host_ + "\r\n" + "X-Device-Token: " + token_ + "\r\n" +
                        "Accept: application/json\r\nConnection: close\r\n";
  if (!body.empty()) {
    request += "Content-Type: application/json\r\nContent-Length: " +
               std::to_string(body.size()) + "\r\n";
  }
  request += "\r\n" + body;
  bool written = ::send(fd, request.data(), request.size(), MSG_NOSIGNAL) ==
                 static_cast<ssize_t>(request.size());
  std::string raw;
  char buffer[4096];
  ssize_t count;
  while (written && (count = recv(fd, buffer, sizeof buffer, 0)) > 0) raw.append(buffer, count);
  close(fd);
  size_t headerEnd = raw.find("\r\n\r\n");
  if (headerEnd == std::string::npos || raw.compare(0, 5, "HTTP/") != 0) return response;
  response.status = std::atoi(raw.c_str() + raw.find(' ') + 1);
  std::string headers = raw.substr(0, headerEnd);
  response.body = raw.substr(headerEnd + 4);
  if (headers.find("chunked") != std::string::npos) response.body = unchunk(response.body);
  return response;
}

}  // namespace aquazone
