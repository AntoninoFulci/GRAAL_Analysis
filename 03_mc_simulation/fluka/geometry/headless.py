import runpy
import types
import sys
module = types.ModuleType("vtk")
module.vtkInteractorStyleTrackballCamera = type('UnavailableViewer',(object,),{})
sys.modules["vtk"] = module
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
