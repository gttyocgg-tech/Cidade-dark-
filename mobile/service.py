from android import PythonService

class FabricaService(PythonService):
    def startCommand(self, intent, flags, startId):
        return 1
