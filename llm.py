class ModelRegistry:
    def __init__(self):
        self.models = {}

    def register(self, name, model):
        self.models[name] = model

    def resolve(self, name):
        if name not in self.models:
            raise ValueError(f"Model {name} not found")
        return self.models[name]
        