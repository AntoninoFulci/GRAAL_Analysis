      SUBROUTINE USROUT ( WHAT, SDUM )
      INCLUDE 'dblprc.inc'
      INCLUDE 'dimpar.inc'
      INCLUDE 'iounit.inc'
      INCLUDE 'caslim.inc'
      DIMENSION WHAT(6)
      CHARACTER*8 SDUM
      CALL GRAALCLOSE
      CALL FILECLOSE ( NCASE, TPMEAN, TRNTOT )
      RETURN
      END
