// Implementation file

#include "utils.hpp"
#include <iostream>
#include <algorithm>

// Utility function implementations
std::string format_output(const std::string& input) {
    std::string result = input;
    std::transform(result.begin(), result.end(), result.begin(), ::toupper);
    return result;
}

bool validate_input(int value) {
    return value >= 0 && value <= 100;
}

void log_message(const std::string& level, const std::string& msg) {
    std::cout << "[" << level << "] " << msg << std::endl;
}

// Class implementation
DataProcessor::DataProcessor() : result_(0) {
    log_message("INFO", "DataProcessor created");
}

DataProcessor::~DataProcessor() {
    log_message("INFO", "DataProcessor destroyed");
}

void DataProcessor::process(int data) {
    if (validate_input(data)) {
        result_ = data * 2;
        log_message("DEBUG", "Data processed");
    } else {
        log_message("ERROR", "Invalid input");
    }
}

int DataProcessor::get_result() const {
    return result_;
}
