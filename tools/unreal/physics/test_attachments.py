import unittest
from xpbd_reference import ReferenceSolver, Attachment, Edge

AXES=((1,0,0),(0,1,0),(0,0,1))

class AttachmentTests(unittest.TestCase):
    def test_anisotropy(self):
        s=ReferenceSolver([(0,0,0)],[1],[])
        a=Attachment(0,(0,0,0),AXES,(1e-4,1e-3,1e-3))
        for _ in range(240):
            s.step(1/120,forces={0:(10,10,0)},attachments=[a])
        self.assertAlmostEqual(s.x[0][0],.001,places=5)
        self.assertAlmostEqual(s.x[0][1],.01,places=5)
    def test_rotated_frame(self):
        s=ReferenceSolver([(0,0,0)],[1],[])
        a=Attachment(0,(0,0,0),((0,1,0),(-1,0,0),(0,0,1)),(0,1e-3,1e-3))
        s.step(1/120,forces={0:(10,10,0)},attachments=[a])
        self.assertAlmostEqual(s.x[0][1],0)
        self.assertGreater(s.x[0][0],0)
    def test_compression(self):
        results=[]
        for gain in (0,20):
            s=ReferenceSolver([(0,0,0),(0,0,1)],[0,1],[Edge(0,1,1,.01,gain)])
            for _ in range(1200):
                s.step(1/120,forces={1:(0,0,-20)})
            results.append(s.x[1][2])
        self.assertGreater(results[1],results[0])
        self.assertLess(results[1],1)
    def test_invalid_frame(self):
        s=ReferenceSolver([(0,0,0)],[1],[])
        with self.assertRaises(ValueError):
            s.step(.01,attachments=[Attachment(0,(0,0,0),(AXES[0],)*3,(0,0,0))])

if __name__=="__main__":
    unittest.main()
