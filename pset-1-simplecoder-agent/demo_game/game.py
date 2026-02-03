class Game:
    def __init__(self):
        self.rooms = {
            "start_room": {
                "name": "Start Room",
                "description": "You are in a dimly lit room. There's a dusty old book on a table.",
                "exits": {"north": "hallway"},
                "items": ["book"]
            },
            "hallway": {
                "name": "Hallway",
                "description": "A long, narrow hallway. You see a shiny key on the floor.",
                "exits": {"south": "start_room", "east": "treasure_room"},
                "items": ["key"]
            },
            "treasure_room": {
                "name": "Treasure Room",
                "description": "Congratulations! You found the treasure room! It's filled with gold and jewels.",
                "exits": {"west": "hallway"},
                "items": ["gold", "jewels"]
            }
        }
        self.player_location = "start_room"
        self.player_inventory = []

    def _get_current_room(self):
        return self.rooms[self.player_location]

    def look(self):
        current_room = self._get_current_room()
        output = f"\n{current_room['name']}\n"
        output += f"{current_room['description']}\n"

        if current_room['items']:
            output += "Items visible: " + ", ".join(current_room['items']) + ".\n"
        else:
            output += "No items visible.\n"

        exits = ", ".join(current_room['exits'].keys())
        output += f"Available exits: {exits}.\n"
        return output

    def go(self, direction):
        current_room = self._get_current_room()
        if direction in current_room['exits']:
            self.player_location = current_room['exits'][direction]
            return self.look()
        else:
            return "You can't go that way."

    def take(self, item_name):
        current_room = self._get_current_room()
        if item_name in current_room['items']:
            current_room['items'].remove(item_name)
            self.player_inventory.append(item_name)
            return f"You picked up the {item_name}."
        else:
            return f"There is no {item_name} here."

    def inventory(self):
        if self.player_inventory:
            return "Your inventory: " + ", ".join(self.player_inventory) + "."
        else:
            return "Your inventory is empty."

    def play(self):
    def help_command(self):
        return (
            "Available commands:\n"
            "  look             - Describe your current location.\n"
            "  go <direction>   - Move in a specified direction (e.g., 'go north').\n"
            "  take <item>      - Pick up an item from the current room (e.g., 'take key').\n"
            "  inventory        - List all items in your inventory.\n"
            "  help             - Show this help message.\n"
            "  quit             - Exit the game."
        )

    def play(self):
        print("Welcome to the Simple Text Adventure!")
        print("Type 'help' for a list of commands. Type 'quit' to exit.")
        print(self.look())

        while True:
            command = input("> ").lower().strip()
            if command == "quit":
                print("Thanks for playing!")
                break
            elif command == "look":
                print(self.look())
            elif command.startswith("go "):
                direction = command[3:].strip()
                print(self.go(direction))
            elif command.startswith("take "):
                item_name = command[5:].strip()
                print(self.take(item_name))
            elif command == "inventory":
                print(self.inventory())
            elif command == "help":
                print(self.help_command())
            else:
                print("Invalid command. Type 'help' for a list of commands.")
                print(self.go(direction))
            elif command.startswith("take "):
                item_name = command[5:].strip()
                print(self.take(item_name))
            elif command == "inventory":
                print(self.inventory())
            elif command == "help":
                print(self.help_command())
            else:
                print("Invalid command. Type 'help' for a list of commands.")

if __name__ == "__main__":
    game = Game()
    game.play()
            elif command.startswith("take "):
                item_name = command[5:].strip()
                print(self.take(item_name))
            elif command == "inventory":
                print(self.inventory())
            elif command == "help":
                print(self.help_command())
            else:
                print("Invalid command. Type 'help' for a list of commands.")
            elif command.startswith("take "):
                item_name = command[5:].strip()
                print(self.take(item_name))
            elif command == "inventory":
                print(self.inventory())
            elif command == "help":
                print(self.help_command())
            else:
                print("Invalid command. Type 'help' for a list of commands.")
            elif command.startswith("take "):
                item_name = command[5:].strip()
                print(self.take(item_name))
            elif command == "inventory":
                print(self.inventory())
            elif command == "help":
                print(self.help_command())
            else:
                print("Invalid command. Type 'help' for a list of commands.")

if __name__ == "__main__":
    game = Game()
    game.play()
                print(self.go(direction))
            elif command.startswith("take "):
                item_name = command[5:].strip()
                print(self.take(item_name))
            elif command == "inventory":
                print(self.inventory())
            elif command == "help":
                print(self.help_command())
            else:
                print("Invalid command. Type 'help' for a list of commands.")
            elif command.startswith("go "):
                direction = command[3:].strip()
                print(self.go(direction))
            elif command.startswith("take "):
                item_name = command[5:].strip()
                print(self.take(item_name))
            elif command == "inventory":
                print(self.inventory())
            elif command == "help":
                print(self.help_command())
            else:
                print("Invalid command. Type 'help' for a list of commands.")

if __name__ == "__main__":
    game = Game()
    game.play()
            elif command.startswith("go "):
                direction = command[3:].strip()
                print(self.go(direction))
            elif command.startswith("take "):
                item_name = command[5:].strip()
                print(self.take(item_name))
            elif command == "inventory":
                print(self.inventory())
            elif command == "help":
                print(self.help_command())
            else:
                print("Invalid command. Type 'help' for a list of commands.")
