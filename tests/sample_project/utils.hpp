// Header file with declarations

#ifndef UTILS_HPP
#define UTILS_HPP

#include <string>

// Utility function declarations
std::string format_output(const std::string& input);
bool validate_input(int value);
void log_message(const std::string& level, const std::string& msg);

// Class declaration
class DataProcessor {
public:
    DataProcessor();
    ~DataProcessor();

    void process(int data);
    int get_result() const;

private:
    int result_;
};

#endif // UTILS_HPP
