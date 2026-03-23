// Implementation file with struct usage

#include "structs.hpp"
#include <math.h>
#include <string.h>

// Function that accesses struct members
void move_player(Player* player, int dx, int dy) {
    player->position.x += dx;
    player->position.y += dy;
    player->score += 10;
}

// Function with multiple struct accesses
int get_distance(Point* p1, Point* p2) {
    int dx = p2->x - p1->x;
    int dy = p2->y - p1->y;
    return (int)sqrt(dx * dx + dy * dy);
}

// Function using typedef struct
Color create_color(float r, float g, float b, float a) {
    Color c;
    c.r = r;
    c.g = g;
    c.b = b;
    c.a = a;
    return c;
}

// Function using nested access
void update_player_health(Player* player, int damage) {
    player->health -= damage;
    if (player->health < 0) {
        player->health = 0;
    }
    player->position.x = 0;
}

// Function using local struct
Point create_point(int x, int y) {
    Point p;
    p.x = x;
    p.y = y;
    return p;
}

// Function using chained struct access
int get_player_score(Player* player) {
    return player->score;
}
