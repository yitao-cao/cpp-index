// Sample C++ project for testing cpp-indexer

#include <iostream>
#include <string>
#include <vector>

// Forward declaration
int calculate_sum(int a, int b);
void print_result(const std::string& message);

// A simple utility function
int calculate_sum(int a, int b) {
    return a + b;
}

// Function with multiple parameters
double calculate_average(const std::vector<int>& numbers) {
    if (numbers.empty()) {
        return 0.0;
    }

    int sum = 0;
    for (int num : numbers) {
        sum = calculate_sum(sum, num);
    }

    return static_cast<double>(sum) / numbers.size();
}

// Function that calls other functions
void process_data(const std::vector<int>& data) {
    std::cout << "Processing data..." << std::endl;

    double avg = calculate_average(data);
    std::cout << "Average: " << avg << std::endl;

    print_result("Data processed successfully");
}

// Helper function
void print_result(const std::string& message) {
    std::cout << "[RESULT] " << message << std::endl;
}

// Main function
int main(int argc, char** argv) {
    std::vector<int> numbers = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10};

    process_data(numbers);
    print_result("Program completed");

    return 0;
}
