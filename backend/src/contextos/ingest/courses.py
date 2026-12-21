"""The courses Kubo knows before it has seen a single file of yours.

For each common course: the names students give it, and the words its notes and question
papers use. The sorter (sorter.py) starts from these, then learns from your syllabus, your
folders and your corrections, which always win over this list. A course that isn't here
is learned the same way.

Short names count in file and folder names, and in text only when written in capitals.
"""

from __future__ import annotations

from typing import NamedTuple


class KnownCourse(NamedTuple):
    name: str
    aliases: tuple[str, ...]
    words: str


def _course(name: str, aliases: str, words: str) -> KnownCourse:
    return KnownCourse(name, tuple(a.strip() for a in aliases.split(",") if a.strip()), words)


COURSES: tuple[KnownCourse, ...] = (
    # -- computer science ------------------------------------------------------------------
    _course("Operating Systems", "OS, Operating System",
            "process thread scheduling semaphore mutex monitor deadlock starvation banker "
            "paging segmentation virtual memory frame page replacement fcfs sjf round robin "
            "kernel fragmentation critical section synchronization swapping thrashing inode "
            "disk file system call dispatcher resource allocation graph bounded buffer"),
    _course("Database Management Systems",
            "DBMS, RDBMS, Database Management System, Database Systems, Databases, Database, SQL",
            "sql relational relation schema entity attribute er diagram normalization normal "
            "bcnf functional dependency tuple join query transaction concurrency locking "
            "foreign primary key table select insert mysql sqlite trigger view cursor nosql "
            "mongodb algebra acid commit rollback database"),
    _course("Computer Networks",
            "CN, Computer Network, Computer Networking, Data Communication, "
            "Data Communication and Networking, Networks",
            "network protocol tcp udp ip osi layer routing router packet datagram ethernet "
            "subnet address dns http congestion window crc mac lan wan topology bandwidth "
            "switching socket link transport frame hub bridge arp icmp ospf bgp"),
    _course("Data Structures",
            "DS, DSA, DSC, Data Structure, Data Structures and Applications, "
            "Data Structures and Algorithms",
            "stack queue circular linked list doubly tree binary search traversal inorder "
            "preorder postorder graph hashing collision heap pointer node push pop infix "
            "postfix polynomial sparse array insertion deletion avl leftist bst"),
    _course("Design and Analysis of Algorithms",
            "DAA, ADA, Analysis and Design of Algorithms, Algorithms, Algorithm Design",
            "algorithm greedy dynamic programming knapsack divide conquer backtracking branch "
            "bound asymptotic recurrence complexity efficiency dijkstra kruskal prim floyd "
            "warshall mergesort quicksort huffman salesman strassen polynomial np hard complete "
            "topological sorting brute force spanning heapsort horspool boyer moore queens"),
    _course("Theory of Computation",
            "TOC, ATC, FLAT, Automata Theory, Automata, Formal Languages, "
            "Automata Theory and Computability, Automata Theory and Compiler Design",
            "automata automaton dfa nfa finite state transition regular expression grammar "
            "pushdown pda turing machine context free cfg language accepts string pumping lemma "
            "epsilon closure chomsky greibach decidable undecidable halting minimization"),
    _course("Compiler Design", "CD, Compilers, Compiler, System Software and Compilers",
            "compiler lexical analyzer token parser parsing syntax lex yacc grammar slr lalr "
            "intermediate code generation optimization symbol semantic assembler loader linker"),
    _course("Software Engineering",
            "SE, SEPM, SWE, Software Engineering and Project Management, Software",
            "software agile scrum sprint waterfall requirement sdlc srs uml testing maintenance "
            "spiral cocomo kanban stakeholder prototype validation verification project estimation "
            "risk quality extreme programming manifesto modeling design deployment"),
    _course("Artificial Intelligence", "AI",
            "intelligent agent rational environment heuristic search bfs dfs uninformed informed "
            "best first minimax alpha beta wumpus logic first order inference chaining resolution "
            "knowledge representation planning percept actuator turing unification bayesian"),
    _course("Machine Learning", "ML, AIML, Artificial Intelligence and Machine Learning",
            "learning supervised unsupervised regression classification clustering decision tree "
            "svm neural network gradient overfitting naive bayes knn kmeans training dataset "
            "perceptron entropy gain feature hypothesis bias variance reinforcement"),
    _course("Deep Learning", "DL, Neural Networks",
            "cnn rnn lstm backpropagation convolution transformer activation dropout autoencoder "
            "gan neuron layer gradient softmax relu epoch batch tensor"),
    _course("Web Technology",
            "WT, Web, Web Technologies, Web Programming, Web Development, Full Stack Development, "
            "FSD, Web Technology Lab",
            "html css javascript dom tag form php servlet jsp react node django ajax xml jquery "
            "bootstrap browser session cookie responsive stylesheet"),
    _course("Object Oriented Programming with Java",
            "OOP, OOPS, OOPJ, Java, Java Programming, OOPS with Java, OOP with Java, "
            "Object Oriented Programming, Object Oriented Concepts, Advanced Java",
            "java class object inheritance polymorphism encapsulation abstraction interface "
            "package exception constructor super thread overloading overriding applet swing jdbc "
            "dispatch autoboxing wrapper string buffer final static bytecode jvm"),
    _course("Programming in C",
            "PSP, POP, PPS, CPS, C Programming, C Language, Principles of Programming using C, "
            "Problem Solving through Programming, Programming in C++, C++ Programming",
            "printf scanf array pointer function loop struct string recursion malloc header "
            "variable operator switch flowchart typedef union preprocessor"),
    _course("Python Programming",
            "Python, Introduction to Python Programming, Application Development using Python",
            "python list tuple dictionary lambda numpy pandas indentation module slicing "
            "comprehension matplotlib import def"),
    _course("Discrete Mathematics",
            "DMS, DMGT, Discrete Mathematical Structures, Discrete Maths, Discrete Structures",
            "proposition tautology contradiction contingency predicate logic quantifier lattice "
            "poset hasse relation equivalence pigeonhole induction integers divisibility "
            "combinatorics permutation combination recurrence derangement function group coset "
            "contrapositive inference premises"),
    _course("Digital Electronics",
            "DDCO, DLD, ADE, DE, Digital Logic, Digital Design, Digital Logic Design, "
            "Digital Design and Computer Organization, Analog and Digital Electronics",
            "flip flop gate karnaugh map multiplexer decoder encoder adder boolean nand nor "
            "latch counter shift register verilog combinational sequential minterm maxterm"),
    _course("Computer Organization and Architecture",
            "COA, CAO, Computer Organization, Computer Architecture",
            "instruction addressing pipeline cache register alu bus interrupt dma opcode memory "
            "processor cisc risc microprogrammed control operand fetch"),
    _course("Microcontrollers",
            "MC, MES, MPMC, MP, ARM, Microcontroller, Microprocessors, Microprocessor, Micro, "
            "Microprocessors and Microcontrollers, Microcontroller and Embedded Systems, "
            "Embedded Systems, 8051",
            "microcontroller arm register cpsr spsr pipeline thumb interrupt exception barrel "
            "shifter gpio keil lpc embedded assembly instruction opcode mov ldr str stack "
            "processor core flash timer"),
    _course("Computer Graphics", "CG, CGV, Computer Graphics and Visualization",
            "opengl graphics rasterization bresenham clipping transformation viewing projection "
            "shading polygon glut pixel rotation scaling translation illumination window"),
    _course("Cryptography and Network Security",
            "CNS, Cryptography, Network Security, Information Security, Cyber Security, "
            "Cybersecurity, Information and Network Security",
            "cipher rsa aes des encryption decryption plaintext ciphertext hash digital signature "
            "diffie hellman authentication firewall attack malware phishing certificate"),
    _course("Cloud Computing", "CC, Cloud",
            "cloud virtualization hypervisor saas paas iaas aws azure tenant elasticity vm "
            "container docker kubernetes scalability provisioning"),
    _course("Big Data Analytics", "BDA, Big Data, Data Analytics",
            "hadoop mapreduce hdfs spark hive pig cassandra nosql cluster velocity volume "
            "variety analytics yarn"),
    _course("Data Mining and Data Warehousing", "DMDW, Data Mining, Data Warehousing",
            "mining apriori association olap cube warehouse clustering preprocessing itemset "
            "support confidence classification outlier"),
    _course("Internet of Things", "IOT",
            "iot sensor actuator arduino raspberry mqtt zigbee gateway rfid wireless smart "
            "device bluetooth nodemcu"),
    _course("Natural Language Processing", "NLP",
            "corpus tokenization stemming lemmatization ngram parsing tagging embedding "
            "sentiment morphology wordnet translation"),
    _course("Digital Image Processing", "DIP, Image Processing, Computer Vision",
            "image pixel histogram filtering segmentation edge fourier enhancement morphology "
            "restoration compression grayscale threshold"),
    _course("Unix System Programming", "USP, Unix, Linux, Shell Programming, Unix Programming",
            "unix shell grep awk vi fork exec pipe signal permission directory command script "
            "sed inode daemon chmod"),
    _course("Distributed Systems", "Distributed Computing, Distributed System",
            "distributed remote rmi rpc middleware clock synchronization mutual exclusion "
            "election replication consistency transparency"),
    _course("Mobile Application Development", "MAD, Android, App Development",
            "android activity intent fragment layout manifest gradle kotlin swift adapter"),
    # -- mathematics -------------------------------------------------------------------------
    _course("Mathematics",
            "Maths, Math, M1, M2, M3, M4, Engineering Mathematics, Engineering Maths, "
            "Applied Mathematics, Calculus",
            "derivative integral differential equation matrix rank eigen jacobian taylor "
            "maclaurin partial curvature polar laplace fourier vector curl divergence gradient "
            "beta gamma newton raphson simpson gauss trapezoidal limit euler formula theorem"),
    _course("Linear Algebra", "",
            "matrix eigenvalue eigenvector basis vector space rank orthogonal subspace "
            "transformation span kernel diagonalization determinant"),
    _course("Graph Theory", "",
            "vertex edge graph euler hamiltonian planar coloring chromatic tree matching "
            "isomorphism connectivity"),
    _course("Probability and Statistics", "Statistics, Probability, Probability Theory, Stats",
            "probability distribution random variable mean variance poisson binomial normal "
            "hypothesis regression correlation sampling chi square anova confidence"),
    _course("Operations Research", "Optimization Techniques, Optimization Technique",
            "simplex linear programming transportation duality queuing game constraint "
            "feasible optimal objective maximize minimize"),
    # -- science and first-year engineering ----------------------------------------------------
    _course("Physics", "Phy, Engineering Physics, Applied Physics",
            "laser quantum photon schrodinger semiconductor fiber optic wave diffraction "
            "interference superconductivity phonon electron momentum energy oscillation"),
    _course("Chemistry", "Che, Chem, Engineering Chemistry, Applied Chemistry",
            "corrosion polymer electrochemical cell battery titration nernst electrode fuel "
            "spectroscopy nanomaterial calorific anode cathode reaction acid"),
    _course("Biology", "Bio, Biology for Engineers",
            "cell protein dna enzyme tissue organism gene membrane metabolism"),
    _course("Basic Electrical Engineering",
            "BEE, Electrical, Basic Electrical, Electrical Engineering, "
            "Elements of Electrical Engineering, Introduction to Electrical Engineering",
            "voltage current ohm kirchhoff resistance circuit transformer motor generator power "
            "phase inductance capacitance impedance armature emf winding ac dc"),
    _course("Basic Electronics",
            "Electronics, Analog Electronics, Electronic Devices, Electronic Circuits, "
            "Introduction to Electronics Engineering",
            "diode transistor amplifier rectifier opamp bjt mosfet zener oscillator biasing "
            "emitter collector feedback"),
    _course("Signals and Systems", "Signals",
            "signal convolution fourier laplace impulse response sampling lti ztransform causal "
            "periodic continuous discrete aperiodic"),
    _course("Digital Signal Processing", "DSP",
            "dft fft filter fir iir butterworth chebyshev window convolution matlab decimation "
            "interpolation bilinear"),
    _course("Control Systems", "",
            "transfer function bode nyquist root locus stability feedback pole zero damping "
            "controller"),
    _course("Communication Systems",
            "Analog Communication, Digital Communication, Communication Engineering",
            "modulation demodulation amplitude frequency carrier noise pcm psk fsk qam antenna"),
    _course("VLSI Design", "VLSI", "cmos nmos layout fabrication inverter lithography verilog"),
    _course("Network Analysis",
            "Network Theory, Circuit Theory, Circuit Analysis, Electric Circuits",
            "circuit mesh nodal thevenin norton superposition two port resonance transient "
            "impedance admittance"),
    _course("Electrical Machines", "Electric Motors and Drives, Electrical Machine Design",
            "transformer induction motor synchronous alternator armature slip commutator stator "
            "rotor winding torque"),
    _course("Power Systems", "Power System Analysis, Electrical Power Systems",
            "transmission distribution fault bus load flow relay switchgear generation grid "
            "swing tariff"),
    _course("Power Electronics", "",
            "thyristor scr rectifier inverter chopper igbt firing converter"),
    _course("Electromagnetic Theory", "EMT, Electromagnetics, Electromagnetic Fields",
            "maxwell electrostatic magnetostatic flux divergence gauss ampere faraday wave"),
    _course("Measurements and Instrumentation", "Electronic Instrumentation",
            "bridge transducer oscilloscope voltmeter ammeter calibration galvanometer error"),
    _course("Engineering Mechanics",
            "Mechanics, Elements of Civil Engineering, Basic Civil Engineering, "
            "Elements of Mechanical Engineering",
            "force equilibrium moment friction truss beam centroid inertia couple resultant"),
    _course("Strength of Materials", "SOM, Mechanics of Materials",
            "stress strain bending shear torsion young modulus column deflection"),
    _course("Thermodynamics", "Thermal Engineering",
            "entropy enthalpy heat carnot cycle isothermal adiabatic refrigeration turbine"),
    _course("Fluid Mechanics", "Fluids, Hydraulics",
            "viscosity bernoulli laminar turbulent reynolds pump turbine manometer buoyancy "
            "venturi orifice weir"),
    _course("Heat Transfer", "HMT, Heat and Mass Transfer",
            "conduction convection radiation fin nusselt prandtl exchanger emissivity boiling"),
    _course("Kinematics of Machines",
            "KOM, TOM, Theory of Machines, Dynamics of Machines, DOM, Kinematics",
            "velocity acceleration crank mechanism slider bar chain gear cam follower link "
            "instantaneous governor gyroscope balancing flywheel"),
    _course("Machine Design", "DME, Design of Machine Elements",
            "shaft key coupling bolt weld bearing spring fatigue gear stress factor safety"),
    _course("Manufacturing Processes",
            "Manufacturing Technology, Production Technology, Workshop Technology",
            "casting welding forging rolling machining lathe milling drilling mould extrusion cnc"),
    _course("Materials Science", "Material Science, Metallurgy, Engineering Materials",
            "crystal lattice alloy phase steel hardness dislocation creep annealing composite "
            "ceramic grain"),
    _course("Structural Analysis", "Analysis of Structures, Theory of Structures",
            "beam frame truss influence arch deflection indeterminate slope moment distribution"),
    _course("Reinforced Concrete Design",
            "RCC, RCC Design, Design of RC Structures, Reinforced Concrete, Concrete Technology",
            "concrete reinforcement slab beam column footing cement limit aggregate curing "
            "workability"),
    _course("Surveying", "Survey Engineering, Geomatics",
            "theodolite levelling contour chain compass traverse benchmark tacheometry gps"),
    _course("Geotechnical Engineering", "Soil Mechanics, Foundation Engineering",
            "soil clay permeability consolidation compaction bearing capacity settlement pile "
            "shear"),
    _course("Transportation Engineering", "Highway Engineering",
            "pavement highway traffic bitumen road railway sight superelevation"),
    _course("Engineering Drawing",
            "CAED, CAEG, Engineering Graphics, Computer Aided Engineering Drawing",
            "projection orthographic isometric lamina solid section development drawing"),
    # -- for every branch ---------------------------------------------------------------------
    _course("Environmental Studies",
            "EVS, Environmental Science, Environmental Studies and E-Waste Management",
            "ecosystem pollution biodiversity waste climate renewable ozone environment "
            "sustainable deforestation"),
    _course("Indian Constitution", "COI, CIP, Constitution of India, Constitution",
            "constitution fundamental right directive parliament amendment citizenship "
            "president judiciary article"),
    _course("English",
            "Communicative English, Professional English, Technical English, "
            "Professional Writing Skills in English, Professional Communication",
            "grammar vocabulary comprehension essay paragraph pronunciation listening"),
    _course("Kannada", "Samskrutika Kannada, Balake Kannada", "kannada"),
    _course("Universal Human Values", "UHV", "harmony values ethics self family society"),
    _course("Research Methodology", "RMIPR, Research Methodology and IPR",
            "research literature hypothesis patent copyright trademark intellectual property"),
    _course("Management and Entrepreneurship", "Entrepreneurship, Principles of Management",
            "management planning organizing leadership entrepreneur startup staffing directing"),
    # -- commerce and economics --------------------------------------------------------------
    _course("Accounting", "Financial Accounting, Accountancy, Cost Accounting",
            "ledger journal debit credit balance sheet depreciation partnership voucher"),
    _course("Economics", "Microeconomics, Macroeconomics, Business Economics",
            "demand supply elasticity gdp inflation monopoly utility market equilibrium fiscal"),
    _course("Marketing", "Marketing Management",
            "marketing segmentation branding consumer advertising positioning promotion pricing "
            "retail"),
    _course("Financial Management", "Corporate Finance, Business Finance",
            "capital budgeting npv irr dividend leverage working shareholder cost valuation ratio "
            "portfolio"),
    _course("Human Resource Management", "HRM",
            "recruitment selection appraisal training employee compensation workforce performance"),
    _course("Organisational Behaviour", "Organizational Behavior, Organisational Behavior",
            "motivation maslow leadership personality attitude perception group culture conflict"),
    _course("Taxation", "Direct Taxation, Indirect Taxation, Taxation Laws",
            "tax assessee deduction exemption gst slab residential income salary capital gain"),
    _course("Auditing", "Auditing and Assurance",
            "audit auditor vouching internal control verification report assurance evidence"),
    # -- law -----------------------------------------------------------------------------------
    _course("Business Law", "Company Law, Mercantile Law, Corporate Law, Commercial Law",
            "company contract agency partnership negotiable instrument liability sale goods act "
            "memorandum prospectus"),
    _course("Contract Law", "Law of Contracts, Law of Contract, Contract Act",
            "contract offer acceptance consideration breach void voidable indemnity guarantee "
            "bailment promisor promisee damages treat"),
    _course("Criminal Law", "Penal Code, Law of Crimes, CrPC, Criminal Procedure",
            "crime offence murder culpable homicide theft bail accused punishment prosecution "
            "mens rea"),
    _course("Law of Torts", "Torts, Tort Law",
            "tort negligence nuisance defamation trespass liability plaintiff defendant damages"),
    _course("Constitutional Law", "",
            "constitution writ fundamental right judiciary article amendment federalism preamble "
            "supreme court"),
    # -- medicine and life sciences --------------------------------------------------------------
    _course("Anatomy", "Human Anatomy",
            "muscle nerve artery vein bone humerus femur plexus ligament thorax abdomen limb "
            "skull vertebra"),
    _course("Physiology", "Human Physiology",
            "heart blood cardiac respiration renal hormone neuron reflex kidney pressure "
            "endocrine muscle"),
    _course("Biochemistry", "",
            "enzyme glycolysis krebs amino acid protein lipid carbohydrate metabolism atp vitamin"),
    _course("Pharmacology", "",
            "drug dose receptor agonist antagonist adverse toxicity absorption antibiotic therapy"),
    _course("Pathology", "",
            "inflammation necrosis tumor neoplasia lesion biopsy anemia carcinoma infarction"),
    _course("Microbiology", "",
            "bacteria virus fungi culture gram staining sterilization antibiotic immunity antigen "
            "antibody"),
    _course("Genetics", "Molecular Biology, Genetics and Molecular Biology",
            "gene dna rna chromosome allele mutation transcription translation inheritance mendel "
            "replication"),
    # -- arts and social sciences -----------------------------------------------------------------
    _course("Psychology", "",
            "behaviour cognitive freud memory personality therapy perception conditioning emotion"),
    _course("Sociology", "",
            "society caste class durkheim weber marx culture kinship institution social "
            "stratification"),
    _course("Political Science", "Political Theory",
            "democracy state sovereignty rights liberty election party ideology government"),
    _course("History", "Modern History, Indian History, World History",
            "empire war revolution colonial movement century dynasty independence treaty"),
    _course("Philosophy", "",
            "plato aristotle kant epistemology metaphysics ethics logic knowledge existence"),
)

# Course names that are also everyday words. Alone in a file's name they are only a hint:
# "electrical shop.pdf", "software licence.pdf", "history.pdf" (of a browser).
EVERYDAY = frozenset({
    "software", "web", "cloud", "network", "signal", "mechanic", "electrical", "electronic",
    "marketing", "fluid", "android", "history", "english", "constitution", "database", "compiler",
    "algorithm", "entrepreneurship", "algorithm design", "app development", "web development",
    "torts", "cyber security", "cybersecurity", "data analytic", "statistic",
})
