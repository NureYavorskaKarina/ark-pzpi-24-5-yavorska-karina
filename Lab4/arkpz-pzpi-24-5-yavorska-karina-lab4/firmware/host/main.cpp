// Host simulator of the AquaZone IoT node.
//
// Runs the same Node logic as the ESP32 firmware against a simulated soil and
// tank and the real server over HTTP. Console lines are node commands
// (help, status, set, save, calibrate, run, stop) or "sim ..." commands that
// change the simulated world.
//
//   ./build/aquazone-sim [--config node.cfg] [--speed 1]

#include <poll.h>
#include <unistd.h>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <iostream>
#include <sstream>
#include <thread>

#include "HttpTransport.h"
#include "Node.h"
#include "SimulatedHal.h"

using namespace aquazone;

namespace {

class FileStorage : public Storage {
 public:
  explicit FileStorage(std::string path) : path_(std::move(path)) {}
  bool load(std::string& text) override {
    std::ifstream in(path_);
    if (!in) return false;
    std::stringstream content;
    content << in.rdbuf();
    text = content.str();
    return true;
  }
  bool save(const std::string& text) override {
    std::ofstream out(path_);
    out << text;
    return static_cast<bool>(out);
  }

 private:
  std::string path_;
};

class ConsoleLogger : public Logger {
 public:
  void log(const std::string& line) override {
    std::time_t now = std::time(nullptr);
    char stamp[16];
    std::strftime(stamp, sizeof stamp, "%H:%M:%S", std::localtime(&now));
    std::printf("[%s] %s\n", stamp, line.c_str());
    std::fflush(stdout);
  }
};

// Returns true when a whole line was read; sets ``closed`` when input ended (Ctrl+D).
// Lines already buffered by std::cin are taken first: poll() sees only the kernel buffer.
bool readLine(std::string& line, bool& closed) {
  pollfd input{STDIN_FILENO, POLLIN, 0};
  if (std::cin.rdbuf()->in_avail() <= 0 && poll(&input, 1, 0) <= 0) return false;
  if (std::getline(std::cin, line)) return true;
  closed = true;
  return false;
}

}  // namespace

int main(int argc, char** argv) {
  std::string configPath = "node.cfg";
  double speed = 1;
  for (int i = 1; i + 1 < argc; i += 2) {
    if (std::strcmp(argv[i], "--config") == 0) configPath = argv[i + 1];
    if (std::strcmp(argv[i], "--speed") == 0) speed = std::atof(argv[i + 1]);
  }
  std::ios::sync_with_stdio(false);  // std::cin keeps its own buffer, see readLine()
  FileStorage storage(configPath);
  ConsoleLogger logger;
  HttpTransport transport;
  SimulatedHal hal(speed);
  Node node(hal, transport, storage, logger);
  hal.attach(node.config());
  node.begin();
  logger.log("type help for node commands, sim for simulator commands, quit to exit");

  std::string line;
  bool closed = false;
  while (!hal.restartRequested() && !closed) {
    node.loop();
    while (readLine(line, closed)) {
      if (line == "quit" || line == "exit") return 0;
      std::string answer = line.rfind("sim", 0) == 0 ? hal.command(line) : node.handleCommand(line);
      if (!answer.empty()) std::printf("%s\n", answer.c_str());
      std::fflush(stdout);
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
  }
  logger.log(closed ? "input closed, exiting" : "restart requested, exiting");
  return 0;
}
