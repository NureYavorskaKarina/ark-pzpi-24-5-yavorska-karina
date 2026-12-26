// Tiny unit test runner: TEST(name) { CHECK(...); } and RUN_ALL_TESTS().
#pragma once

#include <cmath>
#include <cstdio>
#include <functional>
#include <string>
#include <vector>

namespace minitest {

struct Case {
  const char* name;
  std::function<void()> body;
};

inline std::vector<Case>& cases() {
  static std::vector<Case> all;
  return all;
}

inline int& failures() {
  static int count = 0;
  return count;
}

struct Registrar {
  Registrar(const char* name, std::function<void()> body) { cases().push_back({name, body}); }
};

inline int runAll() {
  int failedCases = 0;
  for (const Case& test : cases()) {
    int before = failures();
    test.body();
    bool ok = failures() == before;
    failedCases += ok ? 0 : 1;
    std::printf("%s %s\n", ok ? "PASS" : "FAIL", test.name);
  }
  std::printf("\n%zu tests, %d failed\n", cases().size(), failedCases);
  return failedCases == 0 ? 0 : 1;
}

}  // namespace minitest

#define TEST(name)                                                   \
  static void name();                                                \
  static minitest::Registrar registrar_##name(#name, name);          \
  static void name()

#define CHECK(condition)                                                            \
  do {                                                                              \
    if (!(condition)) {                                                             \
      std::printf("  %s:%d: CHECK(%s) failed\n", __FILE__, __LINE__, #condition);   \
      ++minitest::failures();                                                       \
    }                                                                               \
  } while (0)

#define CHECK_NEAR(actual, expected, tolerance)                                      \
  do {                                                                               \
    double a_ = (actual), e_ = (expected);                                           \
    if (!(std::fabs(a_ - e_) <= (tolerance))) {                                      \
      std::printf("  %s:%d: %s = %g, expected %g\n", __FILE__, __LINE__, #actual, a_, e_); \
      ++minitest::failures();                                                        \
    }                                                                                \
  } while (0)
