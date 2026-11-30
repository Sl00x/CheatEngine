
class CheatTableEntry:
    def __init__(self, address, type_name, description="No description", value="?"):
        self.address = address
        self.type_name = type_name
        self.description = description
        self.value = value
        self.active = False  # For checkboxes/freezing (future use)

class CheatTable:
    _instance = None
    
    def __init__(self):
        self.entries = []
        self.listeners = []  # Functions to call when table changes
    
    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = CheatTable()
        return cls._instance

    def add_entry(self, address, type_name, description="No description", value="?"):
        entry = CheatTableEntry(address, type_name, description, value)
        self.entries.append(entry)
        self._notify_listeners()
        return entry

    def remove_entry(self, index):
        if 0 <= index < len(self.entries):
            del self.entries[index]
            self._notify_listeners()

    def update_entry(self, index, **kwargs):
        if 0 <= index < len(self.entries):
            entry = self.entries[index]
            for key, val in kwargs.items():
                if hasattr(entry, key):
                    setattr(entry, key, val)
            self._notify_listeners()

    def get_entries(self):
        return self.entries

    def add_listener(self, callback):
        self.listeners.append(callback)

    def remove_listener(self, callback):
        if callback in self.listeners:
            self.listeners.remove(callback)

    def _notify_listeners(self):
        for callback in self.listeners:
            try:
                callback()
            except Exception:
                pass
