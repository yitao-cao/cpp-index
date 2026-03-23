// Header with struct definitions

#ifndef STRUCTS_HPP
#define STRUCTS_HPP

// Simple struct
struct Point {
    int x;
    int y;
};

// Struct with nested struct
struct Player {
    char name[64];
    int health;
    struct Point position;
    int score;
};

// Typedef struct
typedef struct {
    float r;
    float g;
    float b;
    float a;
} Color;

// Struct with pointer member
struct Node {
    int value;
    struct Node* next;
};

// Forward declaration
void move_player(struct Player* player, int dx, int dy);
int get_distance(struct Point* p1, struct Point* p2);

#endif // STRUCTS_HPP
