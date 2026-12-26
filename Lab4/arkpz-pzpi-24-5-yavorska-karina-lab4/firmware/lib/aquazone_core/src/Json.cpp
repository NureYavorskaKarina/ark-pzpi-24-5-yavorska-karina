#include "Json.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace aquazone {

// ---------------------------------------------------------------- writer

void JsonWriter::separator() {
  if (needComma_) out_ += ',';
  needComma_ = true;
}

JsonWriter& JsonWriter::beginObject() {
  separator();
  out_ += '{';
  needComma_ = false;
  return *this;
}

JsonWriter& JsonWriter::endObject() {
  out_ += '}';
  needComma_ = true;
  return *this;
}

JsonWriter& JsonWriter::beginArray() {
  separator();
  out_ += '[';
  needComma_ = false;
  return *this;
}

JsonWriter& JsonWriter::endArray() {
  out_ += ']';
  needComma_ = true;
  return *this;
}

JsonWriter& JsonWriter::key(const std::string& name) {
  separator();
  out_ += '"' + escapeJson(name) + "\":";
  needComma_ = false;
  return *this;
}

JsonWriter& JsonWriter::value(const std::string& text) {
  separator();
  out_ += '"' + escapeJson(text) + '"';
  return *this;
}

JsonWriter& JsonWriter::value(const char* text) { return value(std::string(text)); }

JsonWriter& JsonWriter::value(double number, int decimals) {
  if (!std::isfinite(number)) return null();  // JSON has no NaN or infinity
  separator();
  char buffer[32];
  std::snprintf(buffer, sizeof buffer, "%.*f", decimals, number);
  out_ += buffer;
  return *this;
}

JsonWriter& JsonWriter::value(int64_t number) {
  separator();
  out_ += std::to_string(number);
  return *this;
}

JsonWriter& JsonWriter::value(bool flag) {
  separator();
  out_ += flag ? "true" : "false";
  return *this;
}

JsonWriter& JsonWriter::null() {
  separator();
  out_ += "null";
  return *this;
}

std::string escapeJson(const std::string& text) {
  std::string out;
  for (char c : text) {
    switch (c) {
      case '"': out += "\\\""; break;
      case '\\': out += "\\\\"; break;
      case '\n': out += "\\n"; break;
      case '\r': out += "\\r"; break;
      case '\t': out += "\\t"; break;
      default:
        if (static_cast<unsigned char>(c) < 0x20) {
          char buffer[8];
          std::snprintf(buffer, sizeof buffer, "\\u%04x", c);
          out += buffer;
        } else {
          out += c;  // UTF-8 bytes are copied as is
        }
    }
  }
  return out;
}

// ---------------------------------------------------------------- value access

const JsonValue& JsonValue::operator[](const std::string& name) const {
  static const JsonValue kNull;
  if (type != JsonType::Object) return kNull;
  for (const auto& member : members) {
    if (member.first == name) return member.second;
  }
  return kNull;
}

double JsonValue::asNumber(double fallback) const {
  return type == JsonType::Number ? number : fallback;
}

std::string JsonValue::asString(const std::string& fallback) const {
  return type == JsonType::String ? text : fallback;
}

// ---------------------------------------------------------------- parser

namespace {

const int kMaxDepth = 16;

class Parser {
 public:
  explicit Parser(const std::string& input) : s_(input) {}

  bool parse(JsonValue& out, std::string& error) {
    skipSpace();
    if (!parseValue(out, 0)) {
      error = error_ + " at " + std::to_string(pos_);
      return false;
    }
    skipSpace();
    if (pos_ != s_.size()) {
      error = "trailing characters at " + std::to_string(pos_);
      return false;
    }
    return true;
  }

 private:
  bool fail(const char* message) {
    error_ = message;
    return false;
  }

  void skipSpace() {
    while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\n' || s_[pos_] == '\r' ||
                                s_[pos_] == '\t')) {
      ++pos_;
    }
  }

  bool literal(const char* word) {
    size_t length = std::char_traits<char>::length(word);
    if (s_.compare(pos_, length, word) != 0) return fail("unexpected token");
    pos_ += length;
    return true;
  }

  bool parseValue(JsonValue& out, int depth) {
    if (depth > kMaxDepth) return fail("nesting too deep");
    if (pos_ >= s_.size()) return fail("unexpected end");
    char c = s_[pos_];
    if (c == '{') return parseObject(out, depth);
    if (c == '[') return parseArray(out, depth);
    if (c == '"') {
      out.type = JsonType::String;
      return parseString(out.text);
    }
    if (c == 't' || c == 'f') {
      out.type = JsonType::Bool;
      out.boolean = c == 't';
      return literal(out.boolean ? "true" : "false");
    }
    if (c == 'n') {
      out.type = JsonType::Null;
      return literal("null");
    }
    return parseNumber(out);
  }

  bool parseNumber(JsonValue& out) {
    const char* begin = s_.c_str() + pos_;
    char* end = nullptr;
    double number = std::strtod(begin, &end);
    if (end == begin) return fail("invalid value");
    pos_ += static_cast<size_t>(end - begin);
    out.type = JsonType::Number;
    out.number = number;
    return true;
  }

  bool parseString(std::string& out) {
    ++pos_;  // opening quote
    while (pos_ < s_.size()) {
      char c = s_[pos_++];
      if (c == '"') return true;
      if (c != '\\') {
        out += c;
        continue;
      }
      if (pos_ >= s_.size()) break;
      char escaped = s_[pos_++];
      switch (escaped) {
        case 'n': out += '\n'; break;
        case 't': out += '\t'; break;
        case 'r': out += '\r'; break;
        case 'b': out += '\b'; break;
        case 'f': out += '\f'; break;
        case 'u': {
          if (pos_ + 4 > s_.size()) return fail("bad unicode escape");
          unsigned code = std::strtoul(s_.substr(pos_, 4).c_str(), nullptr, 16);
          pos_ += 4;
          appendUtf8(out, code);
          break;
        }
        default: out += escaped;  // \" \\ \/
      }
    }
    return fail("unterminated string");
  }

  static void appendUtf8(std::string& out, unsigned code) {
    if (code < 0x80) {
      out += static_cast<char>(code);
    } else if (code < 0x800) {
      out += static_cast<char>(0xC0 | (code >> 6));
      out += static_cast<char>(0x80 | (code & 0x3F));
    } else {
      out += static_cast<char>(0xE0 | (code >> 12));
      out += static_cast<char>(0x80 | ((code >> 6) & 0x3F));
      out += static_cast<char>(0x80 | (code & 0x3F));
    }
  }

  bool parseArray(JsonValue& out, int depth) {
    out.type = JsonType::Array;
    ++pos_;
    skipSpace();
    if (pos_ < s_.size() && s_[pos_] == ']') {
      ++pos_;
      return true;
    }
    while (true) {
      JsonValue item;
      skipSpace();
      if (!parseValue(item, depth + 1)) return false;
      out.items.push_back(std::move(item));
      skipSpace();
      if (pos_ >= s_.size()) return fail("unterminated array");
      char c = s_[pos_++];
      if (c == ']') return true;
      if (c != ',') return fail("expected , or ]");
    }
  }

  bool parseObject(JsonValue& out, int depth) {
    out.type = JsonType::Object;
    ++pos_;
    skipSpace();
    if (pos_ < s_.size() && s_[pos_] == '}') {
      ++pos_;
      return true;
    }
    while (true) {
      skipSpace();
      if (pos_ >= s_.size() || s_[pos_] != '"') return fail("expected key");
      std::string name;
      if (!parseString(name)) return false;
      skipSpace();
      if (pos_ >= s_.size() || s_[pos_++] != ':') return fail("expected :");
      skipSpace();
      JsonValue member;
      if (!parseValue(member, depth + 1)) return false;
      out.members.emplace_back(std::move(name), std::move(member));
      skipSpace();
      if (pos_ >= s_.size()) return fail("unterminated object");
      char c = s_[pos_++];
      if (c == '}') return true;
      if (c != ',') return fail("expected , or }");
    }
  }

  const std::string& s_;
  size_t pos_ = 0;
  std::string error_;
};

}  // namespace

bool parseJson(const std::string& input, JsonValue& result, std::string& error) {
  result = JsonValue();
  return Parser(input).parse(result, error);
}

}  // namespace aquazone
